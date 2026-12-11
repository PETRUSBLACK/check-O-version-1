import { useQuery } from "@tanstack/react-query";
import { router } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { WebFrame } from "../components/WebFrame";
import { salonStyles } from "../components/salonUi";
import { Button, EmptyState } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { DeskJob, methodLabel, salonService } from "../services/salon";
import { useAuth } from "../store/auth";
import { colors, fonts, naira } from "../theme";

const time = (iso: string) => new Date(iso).toLocaleTimeString("en-NG", { hour: "numeric", minute: "2-digit" });

/** The receptionist's page: ring up a sale and read the sales she has rung up today. Nothing else. */
export default function DeskHome() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const signOut = useAuth((s) => s.signOut);
  const [leaving, setLeaving] = useState(false);
  const home = useQuery({ queryKey: ["salon-desk"], queryFn: salonService.deskHome });
  const sales = useQuery({ queryKey: ["salon-desk-sales"], queryFn: salonService.deskSales });

  const leave = async () => {
    setLeaving(true);
    await signOut();
  };

  if (home.isPending) {
    return (
      <View style={styles.centre}>
        <ActivityIndicator color={colors.leaf} />
      </View>
    );
  }
  if (home.isError) {
    return (
      <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
        <EmptyState icon="alert-circle" title="Couldn't open the front desk" body={errorMessage(home.error)} />
        <Button title="Try again" variant="secondary" onPress={() => home.refetch()} />
        <Button title="Sign out" variant="secondary" icon="log-out" loading={leaving} onPress={leave} />
      </View>
    );
  }

  const d = home.data;
  return (
    <WebFrame>
      <ScrollView
        style={{ flex: 1 }}
        contentContainerStyle={{ paddingTop: insets.top + 20, paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 16 }}
        refreshControl={
          <RefreshControl
            refreshing={home.isFetching || sales.isFetching}
            onRefresh={() => {
              home.refetch();
              sales.refetch();
            }}
            tintColor={colors.leaf}
          />
        }
      >
        <View style={{ gap: 2 }}>
          <Text style={styles.title}>Front desk</Text>
          <Text style={salonStyles.hint}>
            {d.name} · {d.salon}
          </Text>
        </View>

        <Button title="New sale" icon="plus" onPress={() => router.push("/desk-sell")} />

        <View style={styles.hero}>
          <Text style={styles.heroLabel}>You have rung up today</Text>
          <Text style={styles.heroAmount}>{naira(d.today.total)}</Text>
          <Text style={styles.heroNote}>
            {d.today.sales} {d.today.sales === 1 ? "sale" : "sales"}
          </Text>
        </View>

        <Text style={salonStyles.section}>Your sales today</Text>
        {sales.isPending ? (
          <ActivityIndicator color={colors.leaf} />
        ) : sales.isError ? (
          <Button title="Couldn't load your sales. Try again" variant="secondary" onPress={() => sales.refetch()} />
        ) : sales.data.length === 0 ? (
          <EmptyState icon="shopping-bag" title="No sales yet today" body="Tap New sale when a customer pays." />
        ) : (
          sales.data.map((j) => <SaleCard key={j.id} job={j} />)
        )}

        <Text style={salonStyles.hint}>
          Made a mistake on a sale? Tell the owner. Only the owner can change or cancel a sale.
        </Text>

        <Button title="Sign out" variant="secondary" icon="log-out" loading={leaving} onPress={leave} />
      </ScrollView>
    </WebFrame>
  );
}

function SaleCard({ job }: { job: DeskJob }) {
  const voided = job.status === "voided";
  return (
    <View style={[salonStyles.card, voided && { opacity: 0.55 }]}>
      <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 12 }}>
        <Text style={salonStyles.itemTitle}>
          {time(job.created_at)}
          {job.customer_name ? ` · ${job.customer_name}` : ""}
        </Text>
        <Text style={[salonStyles.itemAmount, voided && { textDecorationLine: "line-through" }]}>{naira(job.total)}</Text>
      </View>
      {job.lines.map((l) => (
        <Text key={l.id} style={salonStyles.itemMeta}>
          {l.description}
          {l.quantity > 1 ? ` × ${l.quantity}` : ""}
          {l.staff_name ? ` · ${l.staff_name}` : ""}
        </Text>
      ))}
      <Text style={salonStyles.itemMeta}>
        {voided ? "Cancelled by the owner" : job.payments.map((p) => `${methodLabel[p.method]} ${naira(p.amount)}`).join(" · ")}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.sand },
  title: { fontFamily: fonts.display, fontSize: 28, color: colors.ink },
  hero: { backgroundColor: colors.forest, borderRadius: 20, padding: 18, gap: 4 },
  heroLabel: { fontFamily: fonts.bodySemibold, fontSize: 14, color: colors.leafSoft },
  heroAmount: { fontFamily: fonts.display, fontSize: 34, color: colors.white },
  heroNote: { fontFamily: fonts.body, fontSize: 13.5, color: colors.leafSoft },
});
