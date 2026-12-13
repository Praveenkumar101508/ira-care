// The test runner has no native font loader (jest-expo's stand-in answers the loaded-fonts question
// with something that is not a list, and expo-font's useFonts throws on it). The bundled Figtree is
// reported as loaded, so every screen is tested drawing in it, as on a phone.
jest.mock('expo-font', () => ({ ...jest.requireActual('expo-font'), useFonts: () => [true, null] }));
