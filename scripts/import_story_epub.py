#!/usr/bin/env python3
"""Convert a local DRM-free Italian EPUB to reviewable Story Time import JSON.

No network access or learner-database changes are made. Chapter boundaries must
come from the publisher's navigation or explicit numbered/Roman headings.
"""
import argparse
import hashlib
from html.entities import name2codepoint
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import stat
import sys
import tempfile
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teacher.story import BOOKS, book_id, clean_source, heading_number, prepare_chapters

MAX_ARCHIVE = 64 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024
MAX_MEMBER = 16 * 1024 * 1024
MAX_XML = 8 * 1024 * 1024
MAX_ENTRIES = 3000
BLOCKS = {'p', 'div', 'section', 'article', 'blockquote', 'li', 'ul', 'ol',
          'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'table', 'tr', 'hr'}
SKIP = {'head', 'script', 'style', 'nav', 'svg'}
HEADING = re.compile(r'^(?:(?:capitolo|chapter|cap\.)\s+)?([0-9]{1,4}|[IVXLCDM]+)[.)]?(?:\s*[-–—:]\s*.*)?$', re.I)


def local_name(tag):
    return tag.rsplit('}', 1)[-1]


def clean_text(text):
    return '\n\n'.join(re.sub(r'\s+', ' ', p).strip() for p in
                       re.split(r'\n\s*\n', text) if p.strip())


def marker_number(text, book):
    match = HEADING.fullmatch(clean_text(text))
    if not match:
        return None
    try:
        return heading_number(match[1], book)
    except ValueError:
        return None


def resolve_reference(base, reference):
    """Resolve an EPUB-internal URI without allowing escape or remote fetching."""
    parsed = urlsplit(reference)
    path = unquote(parsed.path)
    if parsed.scheme or parsed.netloc or parsed.query or '\\' in path or '\0' in path or path.startswith('/'):
        raise ValueError(f'Unsafe or external EPUB reference: {reference!r}')
    target = posixpath.normpath(posixpath.join(posixpath.dirname(base), path)) if path else base
    if target in ('', '.', '..') or target.startswith('../'):
        raise ValueError(f'EPUB reference leaves the archive: {reference!r}')
    return target, unquote(parsed.fragment)


class EpubArchive:
    def __init__(self, path):
        self.path = Path(path)
        if self.path.stat().st_size > MAX_ARCHIVE:
            raise ValueError('EPUB archive is too large (maximum 64 MiB).')
        self.archive = zipfile.ZipFile(self.path)
        self.entries = {}
        try:
            entries = self.archive.infolist()
            if len(entries) > MAX_ENTRIES:
                raise ValueError('EPUB contains too many ZIP entries.')
            total = 0
            for entry in entries:
                name = entry.filename
                parts = PurePosixPath(name).parts
                if (not name or name.startswith('/') or '\\' in name or '\0' in name or
                        '..' in parts or ':' in name or name in self.entries or
                        posixpath.normpath(name.rstrip('/')) != name.rstrip('/')):
                    raise ValueError('Unsafe or duplicate ZIP member path.')
                if stat.S_ISLNK(entry.external_attr >> 16):
                    raise ValueError('EPUB ZIP symlinks are not supported.')
                if entry.flag_bits & 1:
                    raise ValueError('Encrypted EPUB ZIP entries are not supported.')
                total += entry.file_size
                if entry.file_size > MAX_MEMBER or total > MAX_TOTAL:
                    raise ValueError('EPUB expanded size exceeds the safety limit.')
                if entry.file_size > 1024 * 1024 and entry.file_size > max(1, entry.compress_size) * 250:
                    raise ValueError('EPUB ZIP compression ratio exceeds the safety limit.')
                self.entries[name] = entry
            if self.read('mimetype', 100).strip() != b'application/epub+zip':
                raise ValueError('Input is not an EPUB archive (invalid mimetype).')
            if 'META-INF/encryption.xml' in self.entries:
                encryption = self.xml('META-INF/encryption.xml')
                if any(local_name(node.tag) == 'EncryptedData' for node in encryption.iter()):
                    raise ValueError('Encrypted EPUB resources are not supported; provide a DRM-free EPUB without encrypted resources.')
        except Exception:
            self.archive.close()
            raise

    def close(self):
        self.archive.close()

    def read(self, name, maximum=MAX_MEMBER):
        entry = self.entries.get(name)
        if entry is None or entry.is_dir():
            raise ValueError(f'Missing EPUB resource: {name}')
        if entry.file_size > maximum:
            raise ValueError(f'EPUB resource is too large: {name}')
        with self.archive.open(entry) as stream:
            content = stream.read(maximum + 1)
        if len(content) > maximum or len(content) != entry.file_size:
            raise ValueError(f'Invalid EPUB resource size: {name}')
        return content

    def xml(self, name):
        content = self.read(name, MAX_XML)
        # ElementTree does not fetch external DTDs. Also reject custom entities
        # and internal DTD subsets, including their UTF-16/32 encodings.
        flattened = content.replace(b'\0', b'').upper()
        if b'<!ENTITY' in flattened or re.search(br'<!DOCTYPE[^>]*\[', flattened):
            raise ValueError(f'XML entities/internal DTDs are not allowed: {name}')
        try:
            parser = ET.XMLParser()
            # EPUB 2 often declares the external XHTML DTD and uses its named
            # characters. Resolve this fixed local table without fetching DTDs.
            parser.entity.update({name: chr(point) for name, point in name2codepoint.items()})
            return ET.fromstring(content, parser=parser)
        except ET.ParseError as exc:
            raise ValueError(f'Invalid XML in {name}: {exc}') from exc


def document_text(root):
    body = next((node for node in root.iter() if local_name(node.tag) == 'body'), None)
    if body is None:
        raise ValueError('EPUB content document has no XHTML body.')
    pieces, anchors, headings = [], {}, []
    position = 0

    def append(value):
        nonlocal position
        if value:
            pieces.append(value)
            position += len(value)

    def visit(node):
        name = local_name(node.tag)
        if name in SKIP:
            return
        identifier = node.get('id') or node.get('{http://www.w3.org/XML/1998/namespace}id')
        if identifier:
            if identifier in anchors:
                raise ValueError('Duplicate XHTML anchor ID.')
            anchors[identifier] = position
        if re.fullmatch('h[1-6]', name):
            headings.append((position, clean_text(''.join(node.itertext()))))
        if name in BLOCKS:
            append('\n\n')
        elif name == 'br':
            append('\n')
        append(node.text)
        for child in node:
            visit(child)
            append(child.tail)
        if name in BLOCKS:
            append('\n\n')

    visit(body)
    return ''.join(pieces), anchors, headings


def navigation_entries(archive, manifest, spine):
    navs = [item for item in manifest.values() if 'nav' in item['properties'].split()]
    if len(navs) > 1:
        raise ValueError('Multiple EPUB navigation documents are ambiguous.')
    if navs:
        path = navs[0]['path']
        root = archive.xml(path)
        nodes = [node for node in root.iter() if local_name(node.tag) == 'nav' and
                 ('toc' in node.get('{http://www.idpf.org/2007/ops}type', '').split() or
                  'doc-toc' in node.get('role', '').split())]
        if len(nodes) > 1:
            raise ValueError('Multiple EPUB tables of contents are ambiguous.')
        if nodes:
            return [(resolve_reference(path, node.get('href')), clean_text(''.join(node.itertext())))
                    for node in nodes[0].iter() if local_name(node.tag) == 'a' and node.get('href')], 'epub3_navigation'
    ncx = manifest.get(spine.get('toc'))
    if ncx:
        result = []
        for node in archive.xml(ncx['path']).iter():
            if local_name(node.tag) != 'navPoint':
                continue
            content = next((child for child in node if local_name(child.tag) == 'content'), None)
            label = next((child for child in node if local_name(child.tag) == 'navLabel'), None)
            if content is not None and content.get('src'):
                result.append((resolve_reference(ncx['path'], content.get('src')),
                               clean_text(''.join(label.itertext())) if label is not None else ''))
        return result, 'epub2_ncx'
    return [], 'numbered_headings'


def convert_epub(path, book='hitchhikers-guide'):
    book_id(book)
    archive = EpubArchive(path)
    try:
        container = archive.xml('META-INF/container.xml')
        rootfiles = [node.get('full-path') for node in container.iter()
                     if local_name(node.tag) == 'rootfile' and node.get('full-path')]
        if len(rootfiles) != 1:
            raise ValueError('EPUB must have one unambiguous package document.')
        opf, fragment = resolve_reference('', rootfiles[0])
        if fragment:
            raise ValueError('EPUB package document must not have a fragment.')
        package = archive.xml(opf)
        metadata = next((node for node in package if local_name(node.tag) == 'metadata'), None)
        spine = next((node for node in package if local_name(node.tag) == 'spine'), None)
        manifest_node = next((node for node in package if local_name(node.tag) == 'manifest'), None)
        if metadata is None or spine is None or manifest_node is None:
            raise ValueError('EPUB package must contain metadata, manifest, and spine.')
        fields = {}
        for node in metadata:
            key = local_name(node.tag)
            if key in ('title', 'creator', 'contributor', 'language', 'publisher', 'identifier'):
                value = clean_text(''.join(node.itertext()))
                if value:
                    fields.setdefault(key, []).append(value)
        languages = fields.get('language', [])
        if languages and not any(value.lower().split('-')[0].split('_')[0] in ('it', 'ita') for value in languages):
            raise ValueError('This Story Time library requires an Italian EPUB.')
        manifest = {}
        for item in manifest_node:
            if local_name(item.tag) != 'item':
                continue
            identifier, href = item.get('id'), item.get('href')
            if not identifier or not href or identifier in manifest:
                raise ValueError('Invalid or duplicate EPUB manifest item.')
            target, fragment = resolve_reference(opf, href)
            if fragment:
                raise ValueError('EPUB manifest items must reference complete files.')
            manifest[identifier] = {'path': target, 'type': item.get('media-type', ''),
                                    'properties': item.get('properties', '')}
        texts, positions, headings, used = [], {}, [], set()
        offset = 0
        for itemref in spine:
            if local_name(itemref.tag) != 'itemref' or itemref.get('linear', 'yes') == 'no':
                continue
            item = manifest.get(itemref.get('idref'))
            if item is None:
                raise ValueError('EPUB spine references a missing manifest item.')
            if 'nav' in item['properties'].split():
                continue
            if item['type'] != 'application/xhtml+xml':
                raise ValueError('Only XHTML EPUB reading-order documents are supported.')
            target = item['path']
            if target in used:
                raise ValueError('Duplicate EPUB reading-order document.')
            used.add(target)
            text, anchors, document_headings = document_text(archive.xml(target))
            positions[(target, '')] = offset
            for anchor, at in anchors.items():
                positions[(target, anchor)] = offset + at
            headings.extend((offset + at, title) for at, title in document_headings)
            texts.append(text + '\n\n')
            offset += len(text) + 2
        text = ''.join(texts)
        entries, structure = navigation_entries(archive, manifest, spine)
        # Numbered TOC entries identify the novel's chapters without accidentally
        # treating its cover, copyright, or advertising pages as lessons.
        numbered = [(target, title, marker_number(title, book)) for target, title in entries]
        numbered = [entry for entry in numbered if entry[2] is not None]
        boundaries = []
        if numbered:
            selected = numbered
        else:
            selected = [(target, title, index) for index, (target, title) in enumerate(entries, 1)] if len(entries) > 1 else []
        seen = set()
        for target, title, n in selected:
            if target in seen:
                continue
            seen.add(target)
            if target not in positions:
                raise ValueError(f'Chapter navigation target is missing from the reading order: {target}')
            boundaries.append((positions[target], n, title))
        if not boundaries:
            structure = 'numbered_headings'
            boundaries = [(at, marker_number(title, book), title) for at, title in headings
                          if marker_number(title, book) is not None]
            if not boundaries:
                raise ValueError('No clear chapter boundaries. Supply a chapter-structured EPUB or an explicit chapters JSON; no chapters were guessed.')
        starts = [item[0] for item in boundaries]
        numbers = [item[1] for item in boundaries]
        if starts != sorted(set(starts)) or numbers != list(range(1, len(numbers) + 1)):
            raise ValueError('Chapter boundaries must follow the spine and be consecutively numbered from 1. Review the EPUB chapter structure.')
        # A TOC-listed appendix or publisher advertisement after the final
        # numbered chapter must not silently become part of that chapter.
        trailing = [positions[target] for target, _ in entries if target in positions and
                    positions[target] > boundaries[-1][0] and target not in seen]
        final_end = min(trailing) if numbered and trailing else len(text)
        chapters = []
        for i, (start, n, title) in enumerate(boundaries):
            end = boundaries[i + 1][0] if i + 1 < len(boundaries) else final_end
            content = clean_text(text[start:end])
            paragraphs = content.split('\n\n')
            if paragraphs and (paragraphs[0].casefold() == title.casefold() or
                               marker_number(paragraphs[0], book) == n):
                content = '\n\n'.join(paragraphs[1:])
            chapters.append({'number': n, 'title': title or f'Capitolo {n}', 'text': content})
        source = {'title': fields.get('title', [BOOKS[book]['title']])[0],
                  'filename': Path(path).name, 'sha256': hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                  'format': 'EPUB', 'rights': 'User-provided DRM-free EPUB; rights remain with their holders.',
                  'metadata': fields, 'chapter_structure': structure,
                  'excluded_prefix_characters': len(clean_text(text[:boundaries[0][0]])),
                  'excluded_suffix_characters': len(clean_text(text[final_end:])),
                  'excluded_navigation_titles': [title for target, title in entries if numbered and target not in seen],
                  'transcript_kind': 'reference'}
        if not languages:
            source['language_note'] = 'Italian selected by the user; EPUB has no language metadata.'
        prepare_chapters(chapters, clean_source(source), book=book)
        return {'book_id': book, 'language': 'it', 'source': source, 'chapters': chapters}
    finally:
        archive.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--book', choices=BOOKS, required=True)
    parser.add_argument('--input', type=Path, required=True, help='Local DRM-free EPUB')
    parser.add_argument('--output', type=Path, required=True, help='Reviewable Story Time JSON')
    args = parser.parse_args(argv)
    temporary = None
    try:
        if args.input.resolve() == args.output.resolve() or args.output.is_symlink():
            raise ValueError('Output must be a separate regular file, not the EPUB or a symbolic link.')
        result = convert_epub(args.input, args.book)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=args.output.parent,
                                         prefix='.story-epub-', suffix='.json', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        os.replace(temporary, args.output)
        temporary = None
        print(json.dumps({'book_id': args.book, 'chapters': len(result['chapters']),
                          'output': str(args.output), 'installed': False}))
        return 0
    except (OSError, ValueError, zipfile.BadZipFile, NotImplementedError, RuntimeError) as exc:
        print(f'EPUB conversion failed: {exc}', file=sys.stderr)
        return 1
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    raise SystemExit(main())
