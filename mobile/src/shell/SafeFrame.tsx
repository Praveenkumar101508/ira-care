import React, { useContext } from 'react';
import { View } from 'react-native';
import { SafeAreaInsetsContext, type EdgeInsets } from 'react-native-safe-area-context';
import { useColors } from '../ui';

const NONE: EdgeInsets = { top: 0, bottom: 0, left: 0, right: 0 };

/** The system bars' sizes. From Android 15 (target API 35) an app is drawn edge to edge, under the
 *  status bar and the navigation bar, so every screen keeps out of them by these insets. Zero where no
 *  SafeAreaProvider is above (unit tests render screens on their own). */
export function useInsets(): EdgeInsets {
  return useContext(SafeAreaInsetsContext) ?? NONE;
}

/** A screen's frame: the app's background behind the system bars, the content inside them. `bottom` is
 *  false when the tab bar is shown, because the tab bar keeps clear of the navigation bar itself. */
export function SafeFrame({ children, bottom = true }: { children: React.ReactNode; bottom?: boolean }) {
  const c = useColors();
  const i = useInsets();
  return (
    <View style={{ flex: 1, backgroundColor: c.bg, paddingTop: i.top, paddingLeft: i.left, paddingRight: i.right, paddingBottom: bottom ? i.bottom : 0 }}>
      {children}
    </View>
  );
}
