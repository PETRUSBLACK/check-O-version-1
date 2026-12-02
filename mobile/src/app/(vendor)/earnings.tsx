import { Feather } from "@expo/vector-icons";
import { useQuery } from "@tanstack/react-query";
import { router } from "expo-router";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { when } from "../(tabs)/orders";
import { Banner, Button, EmptyState } from "../../components/ui";
import { errorMessage } from "../../config/api";
import { useStatusBar } from "../../hooks/useStatusBar";
import { earningLook, financeService } from "../../services/finance";
import { colors, fonts, naira } from "../../theme";

const PILL = {
  waiting: [colors.saffronSoft, colors.saffronInk],
  active: [colors.blueSoft, colors.blue],
  done: [colors.mint, colors.leaf],
} as const;

export default function Earnings() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const money = useQuery({ queryKey: ["earnings"], queryFn: financeService.earnings });

  if (money.isPending) {
    return (
      <View style={styles.centre}>
        <ActivityIndicator color={colors.leaf} />
      </View>
    );
  }

  if (money.isError) {
    return (
      <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
        <EmptyState icon="alert-circle" title="Couldn't open your earnings" body={errorMessage(money.error)} />
        <Button title="Try again" variant="secondary" onPress={() => money.refetch()} />
      </View>
    );
  }

  const data = money.data;
  const payoutTime = new Date(data.next_payout_at);
  const payoutWhen = `${payoutTime.toLocaleDateString("en-NG", { weekday: "long" })} at 12:00 AM`;
  const nothingYet = data.items.length === 0 && data.settlements.length === 0;

  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: colors.sand }}
      contentContainerStyle={{ paddingTop: insets.top + 20, paddingHorizontal: 20, paddingBottom: 40, gap: 16 }}
      refreshControl={
        <RefreshControl refreshing={money.isFetching && !money.isPending} onRefresh={() => money.refetch()} tintColor={colors.leaf} />
      }
    >
      <Text style={styles.title}>Earnings</Text>

      {!data.bank_details_set ? (
        <Pressable onPress={() => router.push("/bank-details")}>
          <Banner tone="warning" icon="alert-triangle">
            Add your bank details so Check-O knows where to pay you. Tap here.
          </Banner>
        </Pressable>
      ) : null}

      <View style={styles.hero}>
        <Text style={styles.heroLabel}>Ready to be paid</Text>
        <Text style={styles.heroAmount}>{naira(data.ready_to_be_paid)}</Text>
        <Text style={styles.heroNote}>
          Orders the customer has collected or received. Check-O pays this into your bank account {payoutWhen}.
        </Text>
      </View>

      <View style={styles.row}>
        <View style={[styles.small, { flex: 1 }]}>
          <Text style={styles.smallLabel}>Waiting for collection</Text>
          <Text style={styles.smallAmount}>{naira(data.waiting_for_collection)}</Text>
          <Text style={styles.smallNote}>Paid by shoppers, not collected yet</Text>
        </View>
        <View style={[styles.small, { flex: 1 }]}>
          <Text style={styles.smallLabel}>Paid to you so far</Text>
          <Text style={styles.smallAmount}>{naira(data.paid_out_total)}</Text>
          <Text style={styles.smallNote}>
            {Number(data.payout_on_its_way) > 0 ? `${naira(data.payout_on_its_way)} on its way` : "Sent to your bank"}
          </Text>
        </View>
      </View>

      {Number(data.pending_deductions) > 0 ? (
        <Banner tone="info" icon="info">
          {naira(data.pending_deductions)} will be taken off your next payout (a refund or fee).
        </Banner>
      ) : null}

      {nothingYet ? (
        <EmptyState
          icon="credit-card"
          title="No payments yet"
          body="When a shopper pays for one of your orders, it shows up here straight away."
        />
      ) : null}

      {data.settlements.length > 0 ? (
        <View style={{ gap: 10 }}>
          <Text style={styles.section}>Payouts</Text>
          {data.settlements.map((p) => (
            <View key={p.id} style={styles.item}>
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={styles.itemTitle}>{new Date(p.date).toLocaleDateString("en-NG", { day: "numeric", month: "short", year: "numeric" })}</Text>
                <Text style={styles.itemMeta}>
                  {p.order_count} {p.order_count === 1 ? "order" : "orders"}
                  {p.transfer_reference ? ` · Ref ${p.transfer_reference}` : ""}
                </Text>
              </View>
              <View style={{ alignItems: "flex-end", gap: 4 }}>
                <Text style={styles.itemAmount}>{naira(p.net_amount)}</Text>
                <View style={[styles.pill, { backgroundColor: p.status === "paid" ? colors.mint : colors.saffronSoft }]}>
                  <Text style={[styles.pillText, { color: p.status === "paid" ? colors.leaf : colors.saffronInk }]}>
                    {p.status === "paid" ? "Paid" : "To be paid"}
                  </Text>
                </View>
              </View>
            </View>
          ))}
        </View>
      ) : null}

      {data.items.length > 0 ? (
        <View style={{ gap: 10 }}>
          <Text style={styles.section}>Successful payments</Text>
          {data.items.map((e) => {
            const look = earningLook(e.state);
            const palette = PILL[look.tone];
            return (
              <Pressable key={e.order_id} onPress={() => router.push(`/vendor-order/${e.order_id}`)} style={styles.item}>
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={styles.itemTitle}>#{e.order_id.slice(0, 8).toUpperCase()}</Text>
                  <Text style={styles.itemMeta}>
                    {e.paid_at ? when(e.paid_at) : ""}
                    {Number(e.commission) > 0 ? ` · Check-O fee ${naira(e.commission)}` : ""}
                  </Text>
                </View>
                <View style={{ alignItems: "flex-end", gap: 4 }}>
                  <Text style={styles.itemAmount}>{naira(e.amount)}</Text>
                  <View style={[styles.pill, { backgroundColor: palette[0] }]}>
                    <Text style={[styles.pillText, { color: palette[1] }]}>{look.label}</Text>
                  </View>
                </View>
              </Pressable>
            );
          })}
        </View>
      ) : null}

      {data.bank_details_set ? (
        <Button title="Change bank details" variant="secondary" icon="edit-2" onPress={() => router.push("/bank-details")} />
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.sand },
  title: { fontFamily: fonts.display, fontSize: 28, color: colors.ink, letterSpacing: -0.6 },
  hero: { backgroundColor: colors.forest, borderRadius: 20, padding: 20, gap: 6 },
  heroLabel: { fontFamily: fonts.bodySemibold, fontSize: 14, color: colors.leafSoft },
  heroAmount: { fontFamily: fonts.display, fontSize: 38, color: colors.white, letterSpacing: -1 },
  heroNote: { fontFamily: fonts.body, fontSize: 13.5, lineHeight: 19, color: colors.leafSoft },
  row: { flexDirection: "row", gap: 12 },
  small: { backgroundColor: colors.white, borderRadius: 16, borderWidth: 1, borderColor: colors.line, padding: 14, gap: 4 },
  smallLabel: { fontFamily: fonts.bodySemibold, fontSize: 12.5, color: colors.muted },
  smallAmount: { fontFamily: fonts.displayBold, fontSize: 20, color: colors.ink },
  smallNote: { fontFamily: fonts.body, fontSize: 12, color: colors.muted },
  section: { fontFamily: fonts.displayBold, fontSize: 17, color: colors.ink, marginTop: 4 },
  item: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    backgroundColor: colors.white,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: colors.line,
    padding: 14,
  },
  itemTitle: { fontFamily: fonts.bodyBold, fontSize: 15, color: colors.ink },
  itemMeta: { fontFamily: fonts.body, fontSize: 12.5, color: colors.muted },
  itemAmount: { fontFamily: fonts.displayBold, fontSize: 16, color: colors.ink },
  pill: { paddingHorizontal: 9, paddingVertical: 3, borderRadius: 999 },
  pillText: { fontFamily: fonts.bodySemibold, fontSize: 11.5 },
});
