import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { ActivityIndicator, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Chip, ScreenHeader, salonStyles } from "../components/salonUi";
import { Button, EmptyState } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { categoryLabel, isoDay, methodLabel, PayMethod, salonService } from "../services/salon";
import { colors, fonts, naira } from "../theme";

type Range = "today" | "week" | "month" | "last";

function bounds(range: Range): [string, string] {
  const now = new Date();
  if (range === "today") return [isoDay(now), isoDay(now)];
  if (range === "week") return [isoDay(new Date(now.getFullYear(), now.getMonth(), now.getDate() - 6)), isoDay(now)];
  if (range === "last") {
    return [isoDay(new Date(now.getFullYear(), now.getMonth() - 1, 1)), isoDay(new Date(now.getFullYear(), now.getMonth(), 0))];
  }
  return [isoDay(new Date(now.getFullYear(), now.getMonth(), 1)), isoDay(now)];
}

export default function SalonReport() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const [range, setRange] = useState<Range>("month");
  const [from, to] = useMemo(() => bounds(range), [range]);
  const report = useQuery({ queryKey: ["salon-report", from, to], queryFn: () => salonService.report(from, to) });

  return (
    <View style={{ flex: 1, backgroundColor: colors.sand }}>
      <ScreenHeader title="Profit report" />
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, paddingHorizontal: 20, paddingBottom: 12 }}>
        <Chip label="Today" selected={range === "today"} onPress={() => setRange("today")} />
        <Chip label="Last 7 days" selected={range === "week"} onPress={() => setRange("week")} />
        <Chip label="This month" selected={range === "month"} onPress={() => setRange("month")} />
        <Chip label="Last month" selected={range === "last"} onPress={() => setRange("last")} />
      </View>

      {report.isPending ? (
        <View style={styles.centre}>
          <ActivityIndicator color={colors.leaf} />
        </View>
      ) : report.isError ? (
        <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
          <EmptyState icon="alert-circle" title="Couldn't load the report" body={errorMessage(report.error)} />
          <Button title="Try again" variant="secondary" onPress={() => report.refetch()} />
        </View>
      ) : (
        <ScrollView
          contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 14 }}
          refreshControl={<RefreshControl refreshing={report.isFetching} onRefresh={() => report.refetch()} tintColor={colors.leaf} />}
        >
          <View style={styles.hero}>
            <Text style={styles.heroLabel}>Profit</Text>
            <Text style={[styles.heroAmount, Number(report.data.profit) < 0 && { color: "#FFB4AB" }]}>{naira(report.data.profit)}</Text>
            <Text style={styles.heroNote}>
              {report.data.sales} {report.data.sales === 1 ? "sale" : "sales"} · takings minus staff commission, cost of goods and expenses
            </Text>
          </View>

          <View style={salonStyles.card}>
            <Line label="Takings" value={naira(report.data.takings)} />
            <Line label="Staff commission" value={`- ${naira(report.data.commission)}`} />
            <Line label="Salon keeps" value={naira(report.data.salon_keeps)} bold />
            {Number(report.data.cost_of_goods ?? 0) > 0 ? (
              <Line label="Cost of goods sold" value={`- ${naira(report.data.cost_of_goods ?? 0)}`} />
            ) : null}
            <Line label="Expenses" value={`- ${naira(report.data.expenses)}`} />
            <Line label="Profit" value={naira(report.data.profit)} bold />
          </View>

          <View style={salonStyles.card}>
            <Text style={salonStyles.section}>How customers paid</Text>
            {(["cash", "transfer", "card"] as PayMethod[]).map((m) => (
              <Line key={m} label={methodLabel[m]} value={naira(report.data.by_method[m])} />
            ))}
          </View>

          {report.data.staff.length > 0 ? (
            <View style={salonStyles.card}>
              <Text style={salonStyles.section}>By staff</Text>
              {report.data.staff.map((s) => (
                <Line key={s.staff} label={`${s.name} · sales ${naira(s.sales)}`} value={`${naira(s.commission)} comm.`} />
              ))}
            </View>
          ) : null}

          {report.data.top_services.length > 0 ? (
            <View style={salonStyles.card}>
              <Text style={salonStyles.section}>Best-selling services</Text>
              {report.data.top_services.map((s) => (
                <Line key={s.name} label={`${s.name} × ${s.count}`} value={naira(s.revenue)} />
              ))}
            </View>
          ) : null}

          {(report.data.top_products ?? []).length > 0 ? (
            <View style={salonStyles.card}>
              <Text style={salonStyles.section}>Best-selling products</Text>
              {(report.data.top_products ?? []).map((p) => (
                <Line key={p.name} label={`${p.name} × ${p.count}`} value={naira(p.revenue)} />
              ))}
            </View>
          ) : null}

          {report.data.expenses_by_category.length > 0 ? (
            <View style={salonStyles.card}>
              <Text style={salonStyles.section}>Where the money went</Text>
              {report.data.expenses_by_category.map((c) => (
                <Line key={c.category} label={categoryLabel[c.category]} value={naira(c.total)} />
              ))}
            </View>
          ) : null}
        </ScrollView>
      )}
    </View>
  );
}

function Line({ label, value, bold }: { label: string; value: string; bold?: boolean }) {
  return (
    <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 12 }}>
      <Text style={[salonStyles.itemMeta, bold && { fontFamily: fonts.bodyBold, color: colors.ink }, { flex: 1 }]}>{label}</Text>
      <Text style={bold ? salonStyles.itemAmount : salonStyles.itemTitle}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center" },
  hero: { backgroundColor: colors.forest, borderRadius: 20, padding: 20, gap: 4 },
  heroLabel: { fontFamily: fonts.bodySemibold, fontSize: 14, color: colors.leafSoft },
  heroAmount: { fontFamily: fonts.display, fontSize: 36, color: colors.white },
  heroNote: { fontFamily: fonts.body, fontSize: 13.5, lineHeight: 19, color: colors.leafSoft },
});
