"""Fast batched narration with Qwen3-TTS voice cloning.

The published package drives two transformers through a generic text-generation loop, 16 model
steps per 80 ms audio frame, so most of the time goes to Python. Here one whole frame is captured
as a CUDA graph and replayed, with fixed-size caches. Sampling follows the package's defaults.
"""
import torch
import torch.nn.functional as F
from qwen_tts import Qwen3TTSModel

torch._dynamo.config.recompile_limit = 64      # one variant per batch size
RATE = 24000
FRAME = 1920                    # samples per codec frame
TOP_K, TEMPERATURE, REPEAT = 50, 0.9, 1.05
CONTEXT = 25                    # codec frames of the reference decoded before each clip
DECODE = 400                    # codec frames decoded together, about 2 GB
ROOM = 16000                    # prompts and frames of one batch, about 2 GB of keys and values


def rope(positions, dim, theta):
    inv = theta ** -(torch.arange(0, dim, 2, device=positions.device).float() / dim)
    angle = positions.float()[..., None] * inv
    angle = torch.cat((angle, angle), -1)
    return angle.cos(), angle.sin()


def rotate(x, cos, sin):
    a, b = x.chunk(2, -1)
    return x * cos + torch.cat((-b, a), -1) * sin


def attend(layer, x, cos, sin, keys, values, at, mask):
    """One transformer layer, storing this step's keys and values at positions `at`."""
    a, h = layer.self_attn, layer.input_layernorm(x)
    B, S, _ = h.shape
    split = lambda t: t.view(B, S, -1, a.head_dim)
    q = rotate(a.q_norm(split(a.q_proj(h))).transpose(1, 2), cos, sin)
    k = rotate(a.k_norm(split(a.k_proj(h))).transpose(1, 2), cos, sin)
    keys.index_copy_(2, at, k)
    values.index_copy_(2, at, split(a.v_proj(h)).transpose(1, 2))
    # Two query heads share each key head, so they are laid out as extra query positions.
    heads, groups = keys.shape[1], q.shape[1] // keys.shape[1]
    y = F.scaled_dot_product_attention(q.reshape(B, heads, groups * S, -1), keys, values, attn_mask=mask)
    x = x + a.o_proj(y.reshape(B, heads * groups, S, -1).transpose(1, 2).reshape(B, S, -1))
    return x + layer.mlp(layer.post_attention_layernorm(x))


class Engine:
    def __init__(self, folder, greedy=False):
        self.tts = Qwen3TTSModel.from_pretrained(str(folder), device_map='cuda:0', dtype=torch.bfloat16,
                                                 attn_implementation='sdpa')
        self.model, self.greedy = self.tts.model, greedy
        self.talker = self.model.talker
        self.coder = self.talker.code_predictor
        self.cfg = self.talker.config
        decoder = self.model.speech_tokenizer.model.decoder.float()
        self.decode = torch.compile(decoder.forward, dynamic=False)
        self.talker.get_text_embeddings().cpu()     # 600 MB, needed only to build prompts
        self.layer = torch.compile(attend, fullgraph=True, dynamic=False)

    # ----- prompts -------------------------------------------------------------------------
    @torch.inference_mode()
    def voice(self, audio, text):
        """A reusable voice from a (samples, rate) reference and its exact transcript."""
        item = self.tts.create_voice_clone_prompt(ref_audio=audio, ref_text=text)[0]
        tokens = self.tts._tokenize_texts([self.tts._build_ref_text(text)])[0][:, 3:-2]
        t, c, codes = self.talker, self.cfg, item.ref_code.cuda()
        embed = [t.get_input_embeddings()] + list(self.coder.model.codec_embedding)
        spoken = sum(e(codes[:, i]) for i, e in enumerate(embed))[None]
        return {'codes': codes, 'tokens': tokens, 'spoken': spoken,
                'speaker': item.ref_spk_embedding.to(t.device, t.dtype).view(1, 1, -1)}

    def _codec(self, *ids):
        return self.talker.get_input_embeddings()(torch.tensor([ids], device='cuda'))

    def _text(self, ids):
        return self.talker.text_projection(self.talker.get_text_embeddings()(ids.cpu()).cuda())

    def _prompt(self, text, voice, language):
        c, top = self.cfg, self.model.config
        ids = self.tts._tokenize_texts([self.tts._build_assistant_text(text)])[0]
        bos, eos, pad = self._text(torch.tensor([[top.tts_bos_token_id, top.tts_eos_token_id,
                                                  top.tts_pad_token_id]], device='cuda')).chunk(3, 1)
        head = torch.cat((self._codec(c.codec_think_id, c.codec_think_bos_id, c.codec_language_id[language],
                                      c.codec_think_eos_id), voice['speaker'], self._codec(c.codec_pad_id)), 1)
        words = torch.cat((self._text(torch.cat((voice['tokens'], ids[:, 3:-5]), 1)), eos), 1)
        self.pad = pad
        return torch.cat((self._text(ids[:, :3]), torch.cat((pad.expand(-1, 5, -1), bos), 1) + head,
                          words + self._codec(c.codec_pad_id),
                          torch.cat((self._codec(c.codec_bos_id), voice['spoken']), 1) + pad), 1)[0]

    # ----- one audio frame -------------------------------------------------------------------
    def _sample(self, logits):
        if self.greedy:
            return logits.argmax(-1, keepdim=True)
        best, index = (logits.float() / TEMPERATURE).topk(TOP_K, -1)
        noise = -torch.log(-torch.log(torch.rand_like(best).clamp_(1e-9, 1 - 1e-7)))
        return index.gather(-1, (best + noise).argmax(-1, keepdim=True))

    def _first_code(self, s):
        c, logits = self.cfg, self.talker.codec_head(s['hidden'])[:, 0].float()
        logits = torch.where(s['seen'], torch.where(logits < 0, logits * REPEAT, logits / REPEAT), logits)
        eos = logits[:, c.codec_eos_token_id].masked_fill(s['step'] < 2, -torch.inf)
        logits[:, c.vocab_size - 1024:] = -torch.inf
        logits[:, c.codec_eos_token_id] = eos
        code = self._sample(logits)
        s['seen'].scatter_(1, code, True)
        return code

    def _other_codes(self, s, first):
        """The 15 finer codes of a frame, from a small model that starts afresh every frame."""
        coder, (cos, sin), at = self.coder, s['fine_rope'], s['fine_at']
        codes, summed, code = [first], self.talker.get_input_embeddings()(first), first
        x = coder.small_to_mtp_projection(s['hidden'])
        for i in range(16):
            if i:       # position 0 is the frame's hidden state, position i its i-th code
                x = summed if i == 1 else coder.model.codec_embedding[i - 2](code)
                x = coder.small_to_mtp_projection(x)
            for layer, k, v in zip(coder.model.layers, *s['fine']):
                x = self.layer(layer, x, cos[i], sin[i], k, v, at[i], s['fine_mask'][i])
            if i:
                code = self._sample(coder.lm_head[i - 1](coder.model.norm(x))[:, 0])
                codes.append(code)
                summed = summed + coder.model.codec_embedding[i - 1](code)
        return torch.cat(codes, 1), summed

    def _frame(self, s):
        first = self._first_code(s)
        codes, x = self._other_codes(s, first)
        s['codes'].index_copy_(0, s['step'], codes[None])
        s['done'] |= first[:, 0] == self.cfg.codec_eos_token_id
        s['mask'].index_fill_(3, s['at'], True)
        cos, sin = (r[:, None] for r in rope(s['position'][:, None], self.cfg.head_dim, self.cfg.rope_theta))
        x, cos, sin = x + self.pad, cos.to(x.dtype), sin.to(x.dtype)
        for layer, k, v in zip(self.talker.model.layers, *s['cache']):
            x = self.layer(layer, x, cos, sin, k, v, s['at'], s['mask'])
        s['hidden'].copy_(self.talker.model.norm(x))
        for name in ('step', 'at', 'position'):
            s[name] += 1

    # ----- a batch ---------------------------------------------------------------------------
    @staticmethod
    def fits(letters):
        """How many texts of this length one batch can hold."""
        return min(48, ROOM // (-(-(190 + letters * 9 // 5) // 64) * 64))

    @torch.inference_mode()
    def codes(self, texts, voices, language='italian', limit=None):
        """Codec frames for each text. Similar lengths together waste the least work."""
        limit = limit or 40 + max(len(t) for t in texts) * 3 // 2    # speech needs about 0.85 per letter
        prompts = [self._prompt(t, v, language) for t, v in zip(texts, voices)]
        c, B, S = self.cfg, len(prompts), max(len(p) for p in prompts)
        S += -(S + limit) % 64          # few distinct sizes, so few compilations
        size, dev, kind = S + limit, 'cuda', prompts[0].dtype
        x = torch.stack([F.pad(p, (0, 0, S - len(p), 0)) for p in prompts])
        length = torch.tensor([len(p) for p in prompts], device=dev)
        real = torch.arange(S, device=dev)[None] >= S - length[:, None]
        zeros = lambda layers, width: [torch.zeros(B, c.num_key_value_heads, width, c.head_dim, device=dev, dtype=kind)
                                       for _ in range(layers)]
        layers, fine = c.num_hidden_layers, self.coder.config.num_hidden_layers
        cos, sin = rope(torch.arange(16, device=dev)[:, None], c.head_dim, self.coder.config.rope_theta)
        s = {'cache': (zeros(layers, size), zeros(layers, size)), 'fine': (zeros(fine, 16), zeros(fine, 16)),
             'fine_rope': (cos.to(kind), sin.to(kind)),
             'fine_at': torch.arange(16, device=dev)[:, None],
             'fine_mask': torch.ones(16, 16, device=dev, dtype=torch.bool).tril()[:, None, None, None],
             'mask': F.pad(real, (0, limit)).view(B, 1, 1, size), 'position': length.clone(),
             'at': torch.tensor([S], device=dev), 'step': torch.tensor([0], device=dev),
             'seen': torch.zeros(B, c.vocab_size, dtype=torch.bool, device=dev),
             'done': torch.zeros(B, dtype=torch.bool, device=dev),
             'codes': torch.zeros(limit, B, 16, dtype=torch.long, device=dev)}
        cos, sin = (r[:, None].to(kind) for r in rope((real.cumsum(1) - 1).clamp_min(0), c.head_dim, c.rope_theta))
        causal = real[:, None, None] & torch.ones(S, S, dtype=torch.bool, device=dev).tril()
        mask = F.pad(causal | torch.eye(S, dtype=torch.bool, device=dev), (0, limit)).repeat(1, 1, 2, 1)
        for layer, k, v in zip(self.talker.model.layers, *s['cache']):
            x = attend(layer, x, cos, sin, k, v, torch.arange(S, device=dev), mask)
        s['hidden'] = self.talker.model.norm(x[:, -1:]).clone()
        del x, mask, causal, cos, sin
        # Compile both layer shapes before recording; the first frame overwrites what this writes.
        cos, sin = (r[:, None].to(kind) for r in rope(s['position'][:, None], c.head_dim, c.rope_theta))
        self.layer(self.talker.model.layers[0], s['hidden'], cos, sin, s['cache'][0][0], s['cache'][1][0], s['at'], s['mask'])
        self.layer(self.coder.model.layers[0], self.coder.small_to_mtp_projection(s['hidden']), s['fine_rope'][0][0],
                   s['fine_rope'][1][0], s['fine'][0][0], s['fine'][1][0], s['fine_at'][0], s['fine_mask'][0])
        graph = torch.cuda.CUDAGraph()
        with torch.cuda.graph(graph):      # recording does not run the frame
            self._frame(s)
        for step in range(limit):
            graph.replay()
            if step % 6 == 5 and bool(s['done'].all()):
                break
        frames, ended = s['codes'][:step + 1].transpose(0, 1), s['done'].tolist()
        first = (frames[:, :, 0] == c.codec_eos_token_id).int().argmax(1).tolist()
        result = [f[:n].clone() if e else f.clone() for f, n, e in zip(frames, first, ended)]
        del graph, s
        return result, ended

    @torch.inference_mode()
    def sound(self, codes, voices):
        """Waveforms in full precision: half precision adds noise only 25 dB below the voice."""
        jobs, result = {}, [None] * len(codes)
        for i, (c, v) in enumerate(zip(codes, voices)):
            c = torch.cat((v['codes'][-CONTEXT:], c))
            width = -(-len(c) // 64) * 64                   # few distinct sizes, as above
            jobs.setdefault(width, []).append((i, F.pad(c, (0, 0, 0, width - len(c))), len(c)))
        for width, clips in jobs.items():
            group = max(1, DECODE // width)
            for at in range(0, len(clips), group):
                part = clips[at:at + group]
                batch = torch.stack([c for _, c, _ in part] + [part[0][1]] * (group - len(part)))
                waves = self.decode(batch.transpose(1, 2)).squeeze(1).cpu().numpy()
                for (i, _, size), wave in zip(part, waves):
                    result[i] = wave[CONTEXT * FRAME:size * FRAME]
        return result
