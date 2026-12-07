import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Platform, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Chip, ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { methodLabel, PayMethod, salonService } from "../services/salon";
import { colors, fonts, naira } from "../theme";

export default function StaffPay() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();
  const data = useQuery({ queryKey: ["salon-pay"], queryFn: salonService.payOverview });

  const [paying, setPaying] = useState<string | null>(null);
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState<PayMethod>("cash");
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  const pay = useMutation({
    mutationFn: () => salonService.payStaff({ staff: paying!, amount: Number(amount).toFixed(2), method, note: note.trim() }),
    onSuccess: () => {
      setPaying(null);
      setAmount("");
      setNote("");
      setProblem(null);
      queryClient.invalidateQueries({ queryKey: ["salon-pay"] });
      queryClient.invalidateQueries({ queryKey: ["salon-close"] });
      queryClient.invalidateQueries({ queryKey: ["salon-summary"] });
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  if (data.isPending) {
    return (
      <View style={styles.centre}>
        <ActivityIndicator color={colors.leaf} />
      </View>
    );
  }
  if (data.isError) {
    return (
      <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
        <EmptyState icon="alert-circle" title="Couldn't load staff pay" body={errorMessage(data.error)} />
        <Button title="Try again" variant="secondary" onPress={() => data.refetch()} />
      </View>
    );
  }

  const d = data.data;
  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScreenHeader title="Staff pay" />
      <ScrollView
        contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 14 }}
        keyboardShouldPersistTaps="handled"
        refreshControl={<RefreshControl refreshing={data.isFetching} onRefresh={() => data.refetch()} tintColor={colors.leaf} />}
      >
        <View style={styles.hero}>
          <Text style={styles.heroLabel}>Owed to staff</Text>
          <Text style={styles.heroAmount}>{naira(d.total_owed)}</Text>
          <Text style={styles.heroNote}>Commission earned on sales that were not voided, minus what you have already paid.</Text>
        </View>

        {d.staff.length === 0 ? <EmptyState icon="users" title="No staff yet" body="Add staff from the Salon screen." /> : null}

        {d.staff.map((s) => {
          const open = paying === s.staff;
          return (
            <View key={s.staff} style={salonStyles.card}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={salonStyles.itemTitle}>{s.name}</Text>
                  <Text style={salonStyles.itemMeta}>
                    Earned {naira(s.earned)} · Paid {naira(s.paid)}
                  </Text>
                </View>
                <View style={{ alignItems: "flex-end" }}>
                  <Text style={salonStyles.itemAmount}>{naira(s.owed)}</Text>
                  <Text style={salonStyles.itemMeta}>owed</Text>
                </View>
              </View>

              {open ? (
                <>
                  <TextField label="Amount to pay (₦)" value={amount} onChangeText={(t) => setAmount(t.replace(/[^\d.]/g, ""))} keyboardType="decimal-pad" />
                  <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                    {(["cash", "transfer", "card"] as PayMethod[]).map((m) => (
                      <Chip key={m} label={methodLabel[m]} selected={method === m} onPress={() => setMethod(m)} />
                    ))}
                  </View>
                  <TextField label="Note (optional)" value={note} onChangeText={setNote} />
                  {problem ? (
                    <Banner tone="danger" icon="alert-circle">
                      {problem}
                    </Banner>
                  ) : null}
                  <Button
                    title="Record payment"
                    icon="check"
                    loading={pay.isPending}
                    onPress={() => {
                      setProblem(null);
                      if (!amount.trim() || Number(amount) <= 0) return setProblem("Enter the amount.");
                      pay.mutate();
                    }}
                  />
                  <Button title="Cancel" variant="secondary" onPress={() => { setPaying(null); setProblem(null); }} />
                </>
              ) : Number(s.owed) > 0 ? (
                <Button
                  title={`Pay ${s.name}`}
                  variant="secondary"
                  icon="send"
                  onPress={() => {
                    setPaying(s.staff);
                    setAmount(String(Number(s.owed)));
                    setProblem(null);
                  }}
                />
              ) : null}
            </View>
          );
        })}

        {d.payouts.length > 0 ? (
          <View style={{ gap: 10 }}>
            <Text style={salonStyles.section}>Recent payments</Text>
            {d.payouts.map((p) => (
              <View key={p.id} style={salonStyles.rowItem}>
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={salonStyles.itemTitle}>{p.staff_name}</Text>
                  <Text style={salonStyles.itemMeta}>
                    {new Date(p.created_at).toLocaleDateString("en-NG", { day: "numeric", month: "short" })} · {methodLabel[p.method]}
                    {p.note ? ` · ${p.note}` : ""}
                  </Text>
                </View>
                <Text style={salonStyles.itemAmount}>{naira(p.amount)}</Text>
              </View>
            ))}
          </View>
        ) : null}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.sand },
  hero: { backgroundColor: colors.forest, borderRadius: 20, padding: 20, gap: 4 },
  heroLabel: { fontFamily: fonts.bodySemibold, fontSize: 14, color: colors.leafSoft },
  heroAmount: { fontFamily: fonts.display, fontSize: 36, color: colors.white },
  heroNote: { fontFamily: fonts.body, fontSize: 13.5, lineHeight: 19, color: colors.leafSoft },
});
