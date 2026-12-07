import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Chip, ReasonModal, ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { categoryLabel, Expense, ExpenseCategory, methodLabel, PayMethod, salonService } from "../services/salon";
import { colors, fonts, naira } from "../theme";

const CATEGORIES = Object.keys(categoryLabel) as ExpenseCategory[];

export default function Expenses() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();
  const list = useQuery({ queryKey: ["salon-expenses"], queryFn: salonService.expenses });

  const [amount, setAmount] = useState("");
  const [category, setCategory] = useState<ExpenseCategory>("stock");
  const [description, setDescription] = useState("");
  const [method, setMethod] = useState<PayMethod>("cash");
  const [problem, setProblem] = useState<string | null>(null);
  const [voiding, setVoiding] = useState<Expense | null>(null);
  const [voidProblem, setVoidProblem] = useState<string | null>(null);

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["salon-expenses"] });
    queryClient.invalidateQueries({ queryKey: ["salon-close"] });
    queryClient.invalidateQueries({ queryKey: ["salon-report"] });
  };

  const add = useMutation({
    mutationFn: () => salonService.addExpense({ amount: Number(amount).toFixed(2), category, description: description.trim(), method }),
    onSuccess: () => {
      setAmount("");
      setDescription("");
      setProblem(null);
      refresh();
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  const doVoid = useMutation({
    mutationFn: (reason: string) => salonService.voidExpense(voiding!.id, reason),
    onSuccess: () => {
      setVoiding(null);
      setVoidProblem(null);
      refresh();
    },
    onError: (e) => setVoidProblem(errorMessage(e)),
  });

  const total = (list.data ?? []).filter((e) => e.status === "done").reduce((s, e) => s + Number(e.amount), 0);

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScreenHeader title="Expenses" />
      {list.isPending ? (
        <View style={styles.centre}>
          <ActivityIndicator color={colors.leaf} />
        </View>
      ) : list.isError ? (
        <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
          <EmptyState icon="alert-circle" title="Couldn't load expenses" body={errorMessage(list.error)} />
          <Button title="Try again" variant="secondary" onPress={() => list.refetch()} />
        </View>
      ) : (
        <ScrollView
          contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 14 }}
          keyboardShouldPersistTaps="handled"
          refreshControl={<RefreshControl refreshing={list.isFetching} onRefresh={() => list.refetch()} tintColor={colors.leaf} />}
        >
          <View style={salonStyles.card}>
            <Text style={salonStyles.section}>Add an expense</Text>
            <TextField label="Amount (₦)" value={amount} onChangeText={(t) => setAmount(t.replace(/[^\d.]/g, ""))} keyboardType="decimal-pad" />
            <Text style={salonStyles.itemMeta}>What for?</Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
              {CATEGORIES.map((c) => (
                <Chip key={c} label={categoryLabel[c]} selected={category === c} onPress={() => setCategory(c)} />
              ))}
            </View>
            <TextField label="Note (optional)" value={description} onChangeText={setDescription} placeholder="e.g. Hair extensions" />
            <Text style={salonStyles.itemMeta}>How was it paid?</Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
              {(["cash", "transfer", "card"] as PayMethod[]).map((m) => (
                <Chip key={m} label={methodLabel[m]} selected={method === m} onPress={() => setMethod(m)} />
              ))}
            </View>
            {problem ? (
              <Banner tone="danger" icon="alert-circle">
                {problem}
              </Banner>
            ) : null}
            <Button
              title="Save expense"
              icon="check"
              loading={add.isPending}
              onPress={() => {
                setProblem(null);
                if (!amount.trim() || Number(amount) <= 0) return setProblem("Enter the amount.");
                add.mutate();
              }}
            />
          </View>

          <Text style={salonStyles.section}>This month · {naira(total)}</Text>
          {list.data.length === 0 ? (
            <EmptyState icon="file-text" title="No expenses this month" body="Add rent, stock and other costs so you can see your real profit." />
          ) : (
            list.data.map((e) => {
              const voided = e.status === "void";
              return (
                <View key={e.id} style={[salonStyles.card, voided && { opacity: 0.55 }]}>
                  <View style={{ flexDirection: "row", gap: 10 }}>
                    <View style={{ flex: 1, gap: 2 }}>
                      <Text style={salonStyles.itemTitle}>{categoryLabel[e.category]}</Text>
                      <Text style={salonStyles.itemMeta}>
                        {new Date(e.spent_on).toLocaleDateString("en-NG", { day: "numeric", month: "short" })} · {methodLabel[e.method]}
                        {e.description ? ` · ${e.description}` : ""}
                      </Text>
                    </View>
                    <Text style={[salonStyles.itemAmount, voided && { textDecorationLine: "line-through" }]}>{naira(e.amount)}</Text>
                  </View>
                  {voided ? (
                    <Text style={[salonStyles.itemMeta, { color: colors.red }]}>Voided: {e.void_reason}</Text>
                  ) : (
                    <Pressable accessibilityRole="button" onPress={() => setVoiding(e)} hitSlop={8}>
                      <Text style={styles.voidLink}>Void this expense</Text>
                    </Pressable>
                  )}
                </View>
              );
            })
          )}
        </ScrollView>
      )}

      <ReasonModal
        visible={!!voiding}
        title="Void this expense?"
        body="It stays on record, marked as voided, and no longer counts in your profit or in the daily cash."
        confirm="Void expense"
        busy={doVoid.isPending}
        problem={voidProblem}
        onConfirm={(reason) => {
          setVoidProblem(null);
          if (!reason) return setVoidProblem("Say why you are voiding it.");
          doVoid.mutate(reason);
        }}
        onCancel={() => {
          setVoiding(null);
          setVoidProblem(null);
        }}
      />
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center" },
  voidLink: { fontFamily: fonts.bodySemibold, fontSize: 13.5, color: colors.red },
});
