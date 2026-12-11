import {
  BricolageGrotesque_700Bold,
  BricolageGrotesque_800ExtraBold,
} from "@expo-google-fonts/bricolage-grotesque";
import {
  Figtree_400Regular,
  Figtree_500Medium,
  Figtree_600SemiBold,
  Figtree_700Bold,
} from "@expo-google-fonts/figtree";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useFonts } from "expo-font";
import { Stack } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { useAuth } from "../store/auth";
import { colors } from "../theme";

SplashScreen.preventAutoHideAsync().catch(() => {});

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 60_000 } },
});

export default function RootLayout() {
  const [fontsLoaded] = useFonts({
    BricolageGrotesque_700Bold,
    BricolageGrotesque_800ExtraBold,
    Figtree_400Regular,
    Figtree_500Medium,
    Figtree_600SemiBold,
    Figtree_700Bold,
  });
  const status = useAuth((s) => s.status);
  const user = useAuth((s) => s.user);
  const bootstrap = useAuth((s) => s.bootstrap);

  useEffect(() => {
    bootstrap();
  }, [bootstrap]);

  const ready = fontsLoaded && status !== "loading";

  useEffect(() => {
    if (ready) SplashScreen.hideAsync().catch(() => {});
  }, [ready]);

  if (!ready) return null;

  const signedIn = status === "signedIn";
  // One app, two sides. A seller lands on their orders, not on shopping.
  const selling = signedIn && user?.role === "vendor";
  // A salon staff member sees one screen: their own work and pay.
  const staffSide = signedIn && user?.role === "salon_staff";
  // The receptionist sees the front desk: sell, and read her own sales. Works in a browser on Windows too.
  const deskSide = signedIn && user?.role === "salon_frontdesk";

  return (
    <QueryClientProvider client={queryClient}>
      <SafeAreaProvider>
        <StatusBar style="dark" />
        <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.sand } }}>
          <Stack.Protected guard={!signedIn}>
            <Stack.Screen name="sign-in" />
            <Stack.Screen name="register" />
            <Stack.Screen name="forgot-password" />
          </Stack.Protected>
          <Stack.Protected guard={selling}>
            <Stack.Screen name="(vendor)" />
            <Stack.Screen name="vendor-order/[id]" />
            <Stack.Screen name="vendor-product/[id]" />
            <Stack.Screen name="vendor-product/new" />
            <Stack.Screen name="shop-setup" />
            <Stack.Screen name="bank-details" />
            <Stack.Screen name="salon-till" />
            <Stack.Screen name="salon-staff" />
            <Stack.Screen name="salon-staff-edit" />
            <Stack.Screen name="salon-services" />
            <Stack.Screen name="salon-settings" />
            <Stack.Screen name="salon-close" />
            <Stack.Screen name="salon-expenses" />
            <Stack.Screen name="salon-pay" />
            <Stack.Screen name="salon-report" />
            <Stack.Screen name="salon-activity" />
            <Stack.Screen name="shop-stock" />
            <Stack.Screen name="salon-frontdesk" />
          </Stack.Protected>
          <Stack.Protected guard={staffSide}>
            <Stack.Screen name="staff-home" />
            <Stack.Screen name="staff-sell" />
          </Stack.Protected>
          <Stack.Protected guard={deskSide}>
            <Stack.Screen name="desk-home" />
            <Stack.Screen name="desk-sell" />
          </Stack.Protected>
          <Stack.Protected guard={signedIn && !selling && !staffSide && !deskSide}>
            <Stack.Screen name="(tabs)" />
            <Stack.Screen name="shop/[id]" />
            <Stack.Screen name="product/[id]" />
            <Stack.Screen name="order/[id]" />
            <Stack.Screen name="checkout" />
            <Stack.Screen name="order-placed" />
            <Stack.Screen name="pay" />
            <Stack.Screen name="search" />
          </Stack.Protected>
          {/* Both sides of the app get the same inbox, so it sits outside the
              two role groups — a vendor is told about approvals and low stock,
              a shopper about orders, and it is one list of one model.

              KEEP THIS LAST. When the screen a person is on stops being allowed
              (Register, the moment sign-up succeeds), expo-router lands them on
              the FIRST allowed screen in this list. Declared above the role
              groups, that was the inbox: on 2026-10-16 a new shopper finished
              creating an account and was dropped on "Nothing yet". */}
          <Stack.Protected guard={signedIn}>
            <Stack.Screen name="notifications" />
          </Stack.Protected>
        </Stack>
      </SafeAreaProvider>
    </QueryClientProvider>
  );
}
