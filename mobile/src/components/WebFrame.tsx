import { ReactNode } from "react";
import { Platform, View } from "react-native";

import { colors } from "../theme";

/**
 * On a phone this does nothing. In a browser on a Windows PC it keeps the screen to a readable
 * column in the middle instead of stretching a phone layout across a wide monitor.
 */
export function WebFrame({ children, width = 760 }: { children: ReactNode; width?: number }) {
  if (Platform.OS !== "web") return <>{children}</>;
  return (
    <View style={{ flex: 1, alignItems: "center", backgroundColor: colors.sand }}>
      <View style={{ flex: 1, width: "100%", maxWidth: width }}>{children}</View>
    </View>
  );
}
