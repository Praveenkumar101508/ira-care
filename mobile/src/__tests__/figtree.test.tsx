import React from 'react';
import { StyleSheet } from 'react-native';
import renderer, { act } from 'react-test-renderer';
import { FontsProvider, Text, figtreeFamily } from '../appearance/Text';

test('each weight draws with its own Figtree file, as Android needs', () => {
  expect(figtreeFamily(undefined)).toBe('Figtree_400Regular');
  expect(figtreeFamily('normal')).toBe('Figtree_400Regular');
  expect(figtreeFamily('300')).toBe('Figtree_400Regular');
  expect(figtreeFamily('500')).toBe('Figtree_500Medium');
  expect(figtreeFamily('600')).toBe('Figtree_600SemiBold');
  expect(figtreeFamily('bold')).toBe('Figtree_700Bold');
  expect(figtreeFamily('700')).toBe('Figtree_700Bold');
  expect(figtreeFamily('800')).toBe('Figtree_800ExtraBold');
  expect(figtreeFamily(900)).toBe('Figtree_800ExtraBold');
});

function styleOf(tree: renderer.ReactTestRenderer) {
  return StyleSheet.flatten(tree.root.findByType(require('react-native').Text).props.style);
}

test('text is in Figtree once the fonts are ready, at the weight the style asks for', () => {
  let tree!: renderer.ReactTestRenderer;
  act(() => { tree = renderer.create(<FontsProvider value><Text style={{ fontWeight: '700', fontSize: 18 }}>Help</Text></FontsProvider>); });
  const s = styleOf(tree);
  expect(s.fontFamily).toBe('Figtree_700Bold');
  expect(s.fontWeight).toBe('normal');   // the weight is in the file; Android would fake bold on top
  expect(s.fontSize).toBe(18);
});

test('until the fonts are ready, or if they fail, text keeps the system font (negative control)', () => {
  let tree!: renderer.ReactTestRenderer;
  act(() => { tree = renderer.create(<FontsProvider value={false}><Text style={{ fontWeight: '700' }}>Help</Text></FontsProvider>); });
  const s = styleOf(tree);
  expect(s.fontFamily).toBeUndefined();
  expect(s.fontWeight).toBe('700');
});

test('a style that names its own family keeps it (the monospace pairing code)', () => {
  let tree!: renderer.ReactTestRenderer;
  act(() => { tree = renderer.create(<FontsProvider value><Text style={{ fontFamily: 'monospace' }}>4821 7730</Text></FontsProvider>); });
  expect(styleOf(tree).fontFamily).toBe('monospace');
});

test('no screen draws text with React Native’s own Text, which would skip Figtree', () => {
  const { readdirSync, readFileSync, statSync } = require('fs') as typeof import('fs');
  const { join } = require('path') as typeof import('path');
  const files: string[] = [];
  const walk = (d: string) => { for (const f of readdirSync(d)) { const p = join(d, f); if (statSync(p).isDirectory()) { if (f !== '__tests__') walk(p); } else if (p.endsWith('.tsx')) files.push(p); } };
  walk(join(__dirname, '..'));
  const offenders = files.filter((p) => !p.endsWith(join('appearance', 'Text.tsx')))
    .filter((p) => /import \{[^}]*\bText\b[^}]*\} from 'react-native'/s.test(readFileSync(p, 'utf8')));
  expect(offenders).toEqual([]);
});
