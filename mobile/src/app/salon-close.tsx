import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Platform, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { salonService } from "../services/salon";
import { colors, fonts, naira } from "../theme";

export default function DailyClose() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();
  const preview = useQuery({ queryKey: ["salon-close"], queryFn: () => salonService.closePreview() });

  const [counted, setCounted] = useState("");
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    if (preview.data?.closed) {
      setCounted(String(Number(preview.data.closed.counted_cash)));
      setNote(preview.data.closed.note);
    }
  }, [preview.data?.closed?.counted_cash]);

  const save = useMutation({
    mutationFn: () => salonService.closeDay({ counted_cash: Number(counted).toFixed(2), note: note.trim() }),
    onSuccess: () => {
      setProblem(null);
      queryClient.invalidateQueries({ queryKey: ["salon-close"] });
      queryClient.invalidateQueries({ queryKey: ["salon-activity"] });
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  if (preview.isPending) {
    return (
      <View style={styles.centre}>
        <ActivityIndicator color={colors.leaf} />
      </View>
    );
  }
  if (preview.isError) {
    return (
      <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
        <EmptyState icon="alert-circle" title="Couldn't open the daily close" body={errorMessage(preview.error)} />
        <Button title="Try again" variant="secondary" onPress={() => preview.refetch()} />
      </View>
    );
  }

  const p = preview.data;
  const diff = counted.trim() === "" ? null : Math.round((Number(counted) - Number(p.expected_cash)) * 100) / 100;

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScreenHeader title="Close the day" />
      <ScrollView
        contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 16 }}
        keyboardShouldPersistTaps="handled"
        refreshControl={<RefreshControl refreshing={preview.isFetching} onRefresh={() => preview.refetch()} tintColor={colors.leaf} />}
      >
        <View style={styles.hero}>
          <Text style={styles.heroLabel}>Cash that should be in the drawer</Text>
          <Text style={styles.heroAmount}>{naira(p.expected_cash)}</Text>
        </View>

        <View style={salonStyles.card}>
          <Row label="Cash sales today" value={naira(p.cash_sales)} />
          <Row label="Cash spent (expenses)" value={`- ${naira(p.cash_expenses)}`} />
          <Row label="Cash paid to staff" value={`- ${naira(p.cash_paid_to_staff)}`} />
        </View>

        <TextField
          label="Cash you counted (₦)"
          value={counted}
          onChangeText={(t) => setCounted(t.replace(/[^\d.]/g, ""))}
          keyboardType="decimal-pad"
        />

        {diff !== null ? (
          diff === 0 ? (
            <Banner tone="info" icon="check-circle">
              The cash matches.
            </Banner>
          ) : (
            <Banner tone="warning" icon="alert-triangle">
              The cash is {diff < 0 ? "short" : "over"} by {naira(Math.abs(diff))}. Write why below before you close.
            </Banner>
          )
        ) : null}

        <TextField label={diff ? "Why is it different?" : "Note (optional)"} value={note} onChangeText={setNote} />

        {problem ? (
          <Banner tone="danger" icon="alert-circle">
            {problem}
          </Banner>
        ) : null}
        {save.isSuccess && !problem ? (
          <Banner tone="info" icon="check-circle">
            Saved. Today is closed.
          </Banner>
        ) : null}

        <Button
          title={p.closed ? "Update the close" : "Close the day"}
          icon="check"
          loading={save.isPending}
          onPress={() => {
            setProblem(null);
            if (counted.trim() === "") return setProblem("Count the cash and enter the amount.");
            save.mutate();
          }}
        />

        <View style={salonStyles.card}>
          <Text style={salonStyles.section}>Check these against your statements</Text>
          <Text style={salonStyles.hint}>Transfers and card payments are not in the drawer. Compare them with your bank alerts and POS slip.</Text>
          <Row label="Transfers today" value={naira(p.transfer_to_check)} />
          <Row label="Card / POS today" value={naira(p.card_to_check)} />
        </View>

        {p.recent.length > 0 ? (
          <View style={{ gap: 10 }}>
            <Text style={salonStyles.section}>Recent closes</Text>
            {p.recent.map((c) => {
              const d = Number(c.difference);
              return (
                <View key={c.id} style={salonStyles.rowItem}>
                  <View style={{ flex: 1, gap: 2 }}>
                    <Text style={salonStyles.itemTitle}>{new Date(c.day).toLocaleDateString("en-NG", { day: "numeric", month: "short", year: "numeric" })}</Text>
                    <Text style={salonStyles.itemMeta}>
                      Counted {naira(c.counted_cash)} of {naira(c.expected_cash)}
                      {c.note ? ` · ${c.note}` : ""}
                    </Text>
                  </View>
                  <Text style={[salonStyles.itemAmount, { color: d === 0 ? colors.leaf : colors.red }]}>
                    {d === 0 ? "Matched" : `${d < 0 ? "-" : "+"}${naira(Math.abs(d))}`}
                  </Text>
                </View>
              );
            })}
          </View>
        ) : null}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 12 }}>
      <Text style={salonStyles.itemMeta}>{label}</Text>
      <Text style={salonStyles.itemTitle}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.sand },
  hero: { backgroundColor: colors.forest, borderRadius: 20, padding: 20, gap: 4 },
  heroLabel: { fontFamily: fonts.bodySemibold, fontSize: 14, color: colors.leafSoft },
  heroAmount: { fontFamily: fonts.display, fontSize: 36, color: colors.white },
});
