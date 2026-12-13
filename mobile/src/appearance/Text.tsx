import { Figtree_400Regular } from '@expo-google-fonts/figtree/400Regular';
import { Figtree_500Medium } from '@expo-google-fonts/figtree/500Medium';
import { Figtree_600SemiBold } from '@expo-google-fonts/figtree/600SemiBold';
import { Figtree_700Bold } from '@expo-google-fonts/figtree/700Bold';
import { Figtree_800ExtraBold } from '@expo-google-fonts/figtree/800ExtraBold';
import { useFonts } from 'expo-font';
import React, { createContext, forwardRef, useContext } from 'react';
import { StyleSheet, Text as NativeText, type TextProps, type TextStyle } from 'react-native';

/**
 * Figtree, the website's typeface (SIL Open Font License 1.1), bundled with the app: nothing is
 * fetched from a font service, so it works offline and on first launch.
 *
 * React Native does not pick a weight from one family the way a browser does (Android in
 * particular ignores fontWeight on a custom family), so each weight is its own family and the
 * Text below chooses it from the style's fontWeight. Until the fonts are loaded, or if loading
 * fails, text stays in the system font: the app never waits on, or breaks for, a typeface.
 */
export const FIGTREE_FONTS = {
  Figtree_400Regular, Figtree_500Medium, Figtree_600SemiBold, Figtree_700Bold, Figtree_800ExtraBold,
};

/** The Figtree family for a fontWeight: 400 and below regular, 900 and 'bold' as React Native means them. */
export function figtreeFamily(weight: TextStyle['fontWeight']): string {
  const w = weight === 'bold' ? 700 : weight === 'normal' || weight === undefined ? 400 : Number(weight);
  if (!Number.isFinite(w) || w <= 400) return 'Figtree_400Regular';
  if (w <= 500) return 'Figtree_500Medium';
  if (w <= 600) return 'Figtree_600SemiBold';
  if (w <= 700) return 'Figtree_700Bold';
  return 'Figtree_800ExtraBold';
}

/** Loads the bundled weights. True once they can be drawn; false while loading or if they failed. */
export function useFigtree(): boolean {
  const [loaded, error] = useFonts(FIGTREE_FONTS);
  return loaded && !error;
}

const FontsReady = createContext(false);
export const FontsProvider = FontsReady.Provider;

/**
 * The app's Text: React Native's own, set in Figtree once the fonts are ready. A style that names
 * its own fontFamily (the monospace pairing code) keeps it.
 */
export const Text = forwardRef<NativeText, TextProps>(function Text({ style, ...rest }, ref) {
  const ready = useContext(FontsReady);
  if (!ready) return <NativeText ref={ref} style={style} {...rest} />;
  const flat = StyleSheet.flatten(style) ?? {};
  if (flat.fontFamily) return <NativeText ref={ref} style={style} {...rest} />;
  return <NativeText ref={ref} style={[style, { fontFamily: figtreeFamily(flat.fontWeight), fontWeight: 'normal' }]} {...rest} />;
});
