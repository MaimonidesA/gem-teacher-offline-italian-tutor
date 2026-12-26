// The reader's own EPUB books, read on the device itself.

const LIMIT = 120e6;                    // unpacked letters: far above any novel

async function inflate(bytes) {
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

/** name → function that unpacks the file, from the archive's central directory. */
function unzip(buffer) {
  const view = new DataView(buffer), files = new Map();
  let end = buffer.byteLength - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error('Not a ZIP file');
  let at = view.getUint32(end + 16, true), total = 0;
  for (let left = view.getUint16(end + 10, true); left > 0; left--) {
    const [method, packed, size] = [view.getUint16(at + 10, true), view.getUint32(at + 20, true), view.getUint32(at + 24, true)];
    const [name, extra, note, start] = [view.getUint16(at + 28, true), view.getUint16(at + 30, true), view.getUint16(at + 32, true), view.getUint32(at + 42, true)];
    if ((total += size) > LIMIT * 8) throw new Error('Too large');
    files.set(new TextDecoder().decode(new Uint8Array(buffer, at + 46, name)), async () => {
      const from = start + 30 + view.getUint16(start + 26, true) + view.getUint16(start + 28, true);
      const bytes = new Uint8Array(buffer, from, packed);
      return new TextDecoder().decode(method ? await inflate(bytes) : bytes);
    });
    at += 46 + name + extra + note;
  }
  return files;
}

const BLOCKS = 'p,h1,h2,h3,h4,h5,h6,li,blockquote,pre,td,dt,dd,figcaption,div';
const clean = text => text.replace(/\u00ad/g, '').replace(/\s+/g, ' ').trim();

/** The paragraphs of a page: its innermost blocks. */
function paragraphs(page) {
  for (const extra of page.querySelectorAll('script,style,nav,rt,rp,sup a')) extra.remove();
  for (const line of page.querySelectorAll('br')) line.replaceWith(' ');
  const blocks = [...page.querySelectorAll(BLOCKS)].filter(block => !block.querySelector(BLOCKS));
  return (blocks.length ? blocks : [page.body ?? page.documentElement]).map(block => clean(block.textContent)).filter(Boolean);
}

/** A book from a file or its address: {title, author, language, chapters: [{number, title, text}]} */
export async function readEpub(file) {
  const buffer = await (typeof file === 'string' ? await fetch(file) : file).arrayBuffer(), files = unzip(buffer);
  const parse = async (name, type = 'application/xml') => new DOMParser().parseFromString(await files.get(name)(), type);
  const find = (node, name) => [...node.getElementsByTagNameNS('*', name)];
  const root = files.has('META-INF/container.xml') ? find(await parse('META-INF/container.xml'), 'rootfile')[0].getAttribute('full-path')
    : [...files.keys()].find(name => name.endsWith('.opf'));                  // some books forget their index
  const book = await parse(root), base = new URL(root, 'epub:///');
  const items = new Map(find(book, 'item').map(item => [item.id, decodeURIComponent(new URL(item.getAttribute('href'), base).pathname.slice(1))]));
  const about = name => clean(find(book, name)[0]?.textContent ?? '');
  const pages = [], chapters = [];
  for (const entry of find(book, 'itemref')) {
    const file = items.get(entry.getAttribute('idref'));
    if (entry.getAttribute('linear') === 'no' || !files.has(file)) continue;
    const page = await parse(file, 'text/html'), heading = page.querySelector('h1,h2,h3');
    const title = clean(heading?.textContent ?? '').slice(0, 120);
    heading?.remove();
    const text = paragraphs(page).join('\n\n');
    if (text) pages.push({title, text});
  }
  const first = pages.findIndex(({text}) => text.length >= 200);              // after the cover and title pages
  for (const {title, text} of pages.slice(Math.max(0, first))) {
    if (title || !chapters.length) chapters.push({number: chapters.length + 1, title: title || `${chapters.length + 1}`, text});
    else chapters.at(-1).text += '\n\n' + text;                              // a chapter cut into several files
  }
  if (!chapters.length) throw new Error('No text');
  return {title: about('title').slice(0, 120) || 'EPUB', author: about('creator').slice(0, 80), language: about('language').slice(0, 2).toLowerCase(), chapters};
}
