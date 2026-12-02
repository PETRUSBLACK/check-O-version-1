import { Feather } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Banner, Button, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { financeService } from "../services/finance";
import { colors, fonts } from "../theme";

export default function BankDetails() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();

  const saved = useQuery({ queryKey: ["bank-details"], queryFn: financeService.bank });
  const [bankName, setBankName] = useState("");
  const [accountNumber, setAccountNumber] = useState("");
  const [accountName, setAccountName] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  // Fill the boxes once with whatever was saved before.
  useEffect(() => {
    if (saved.data) {
      setBankName(saved.data.bank_name);
      setAccountNumber(saved.data.account_number);
      setAccountName(saved.data.account_name);
    }
  }, [saved.data]);

  const save = useMutation({
    mutationFn: () =>
      financeService.saveBank({
        bank_name: bankName.trim(),
        account_number: accountNumber.trim(),
        account_name: accountName.trim(),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["earnings"] });
      queryClient.invalidateQueries({ queryKey: ["bank-details"] });
      router.back();
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  const submit = () => {
    setProblem(null);
    if (!bankName.trim()) return setProblem("Type the name of your bank.");
    if (!/^\d{10}$/.test(accountNumber.trim())) return setProblem("A Nigerian account number has 10 digits.");
    if (!accountName.trim()) return setProblem("Type the name on the account.");
    save.mutate();
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <View style={[styles.header, { paddingTop: insets.top + 12 }]}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Back"
          onPress={() => (router.canGoBack() ? router.back() : router.replace("/(vendor)/earnings"))}
          style={styles.back}
        >
          <Feather name="arrow-left" size={20} color={colors.ink} />
        </Pressable>
        <Text style={styles.title}>Bank details</Text>
      </View>

      {saved.isPending ? (
        <View style={styles.centre}>
          <ActivityIndicator color={colors.leaf} />
        </View>
      ) : (
        <ScrollView
          contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 30, gap: 16 }}
          keyboardShouldPersistTaps="handled"
        >
          <Text style={styles.lead}>This is where Check-O sends your money each night. Only you and Check-O can see it.</Text>

          <TextField label="Bank name" value={bankName} onChangeText={setBankName} placeholder="e.g. GTBank" autoCapitalize="words" />
          <TextField
            label="Account number"
            value={accountNumber}
            onChangeText={(t) => setAccountNumber(t.replace(/\D/g, "").slice(0, 10))}
            placeholder="10 digits"
            keyboardType="number-pad"
            maxLength={10}
          />
          <TextField label="Name on the account" value={accountName} onChangeText={setAccountName} autoCapitalize="words" />

          {problem ? (
            <Banner tone="danger" icon="alert-circle">
              {problem}
            </Banner>
          ) : null}

          <Button title="Save bank details" icon="check" loading={save.isPending} onPress={submit} />
        </ScrollView>
      )}
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center" },
  header: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 20, paddingBottom: 14 },
  back: {
    width: 44,
    height: 44,
    borderRadius: 22,
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.white,
    alignItems: "center",
    justifyContent: "center",
  },
  title: { flex: 1, fontFamily: fonts.display, fontSize: 22, color: colors.ink, letterSpacing: 0.5 },
  lead: { fontFamily: fonts.body, fontSize: 14.5, lineHeight: 21, color: colors.muted },
});
