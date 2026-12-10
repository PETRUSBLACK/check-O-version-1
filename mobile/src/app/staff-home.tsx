import { useQuery } from "@tanstack/react-query";
import { router } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { salonStyles } from "../components/salonUi";
import { Button, EmptyState } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { methodLabel, salonService } from "../services/salon";
import { useAuth } from "../store/auth";
import { colors, fonts, naira } from "../theme";

/** The only screen a salon staff member sees: their own work and what they are owed. */
export default function StaffHome() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const signOut = useAuth((s) => s.signOut);
  const [leaving, setLeaving] = useState(false);
  const me = useQuery({ queryKey: ["salon-my"], queryFn: salonService.my });

  if (me.isPending) {
    return (
      <View style={styles.centre}>
        <ActivityIndicator color={colors.leaf} />
      </View>
    );
  }

  if (me.isError) {
    return (
      <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
        <EmptyState icon="alert-circle" title="Couldn't open your page" body={errorMessage(me.error)} />
        <Button title="Try again" variant="secondary" onPress={() => me.refetch()} />
        <Button title="Sign out" variant="secondary" icon="log-out" loading={leaving} onPress={async () => { setLeaving(true); await signOut(); }} />
      </View>
    );
  }

  const d = me.data;
  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: colors.sand }}
      contentContainerStyle={{ paddingTop: insets.top + 20, paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 16 }}
      refreshControl={<RefreshControl refreshing={me.isFetching} onRefresh={() => me.refetch()} tintColor={colors.leaf} />}
    >
      <View style={{ gap: 2 }}>
        <Text style={styles.title}>Hello, {d.name}</Text>
        <Text style={salonStyles.hint}>{d.salon}</Text>
      </View>

      <Button title="New sale" icon="plus" onPress={() => router.push("/staff-sell")} />

      <View style={styles.hero}>
        <Text style={styles.heroLabel}>Your shop owes you</Text>
        <Text style={styles.heroAmount}>{naira(d.balance.owed)}</Text>
        <Text style={styles.heroNote}>
          Earned {naira(d.balance.earned)} in total, paid to you so far {naira(d.balance.paid)}.
        </Text>
      </View>

      <View style={styles.row}>
        <View style={[styles.small, { flex: 1 }]}>
          <Text style={styles.smallLabel}>Today</Text>
          <Text style={styles.smallAmount}>{naira(d.today.commission)}</Text>
          <Text style={styles.smallNote}>commission on {naira(d.today.sales)} of work</Text>
        </View>
        <View style={[styles.small, { flex: 1 }]}>
          <Text style={styles.smallLabel}>This month</Text>
          <Text style={styles.smallAmount}>{naira(d.this_month.commission)}</Text>
          <Text style={styles.smallNote}>commission on {naira(d.this_month.sales)} of work</Text>
        </View>
      </View>

      <View style={{ gap: 10 }}>
        <Text style={salonStyles.section}>Your recent work</Text>
        {d.recent.length === 0 ? (
          <EmptyState icon="scissors" title="No work recorded yet" body="Your services will show here once they are rung up at the till." />
        ) : (
          d.recent.map((r) => (
            <View key={r.id} style={salonStyles.rowItem}>
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={salonStyles.itemTitle}>
                  {r.description}
                  {r.quantity > 1 ? ` × ${r.quantity}` : ""}
                </Text>
                <Text style={salonStyles.itemMeta}>
                  {new Date(r.when).toLocaleString("en-NG", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })} · {naira(r.line_total)} at{" "}
                  {Number(r.commission_percent)}%
                </Text>
              </View>
              <Text style={salonStyles.itemAmount}>{naira(r.commission_amount)}</Text>
            </View>
          ))
        )}
      </View>

      {d.payouts.length > 0 ? (
        <View style={{ gap: 10 }}>
          <Text style={salonStyles.section}>Paid to you</Text>
          {d.payouts.map((p) => (
            <View key={p.id} style={salonStyles.rowItem}>
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={salonStyles.itemTitle}>{new Date(p.when).toLocaleDateString("en-NG", { day: "numeric", month: "short", year: "numeric" })}</Text>
                <Text style={salonStyles.itemMeta}>
                  {methodLabel[p.method]}
                  {p.note ? ` · ${p.note}` : ""}
                </Text>
              </View>
              <Text style={salonStyles.itemAmount}>{naira(p.amount)}</Text>
            </View>
          ))}
        </View>
      ) : null}

      <Button title="Sign out" variant="secondary" icon="log-out" loading={leaving} onPress={async () => { setLeaving(true); await signOut(); }} />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.sand },
  title: { fontFamily: fonts.display, fontSize: 26, color: colors.ink, letterSpacing: 0.5 },
  hero: { backgroundColor: colors.forest, borderRadius: 20, padding: 20, gap: 4 },
  heroLabel: { fontFamily: fonts.bodySemibold, fontSize: 14, color: colors.leafSoft },
  heroAmount: { fontFamily: fonts.display, fontSize: 36, color: colors.white },
  heroNote: { fontFamily: fonts.body, fontSize: 13.5, lineHeight: 19, color: colors.leafSoft },
  row: { flexDirection: "row", gap: 10 },
  small: { backgroundColor: colors.white, borderRadius: 16, borderWidth: 1, borderColor: colors.line, padding: 12, gap: 4 },
  smallLabel: { fontFamily: fonts.bodySemibold, fontSize: 12.5, color: colors.muted },
  smallAmount: { fontFamily: fonts.bodyBold, fontSize: 18, color: colors.ink },
  smallNote: { fontFamily: fonts.body, fontSize: 12, lineHeight: 16, color: colors.muted },
});
