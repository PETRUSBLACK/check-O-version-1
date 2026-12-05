import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Switch, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { salonService } from "../services/salon";
import { colors, fonts } from "../theme";

export default function SalonSettings() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();
  const profile = useQuery({ queryKey: ["salon-profile"], queryFn: salonService.profile });

  const [cash, setCash] = useState(true);
  const [bank, setBank] = useState("");
  const [number, setNumber] = useState("");
  const [holder, setHolder] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    if (profile.data) {
      setCash(profile.data.cash_allowed);
      setBank(profile.data.bank_name);
      setNumber(profile.data.account_number);
      setHolder(profile.data.account_name);
    }
  }, [profile.data]);

  const save = useMutation({
    mutationFn: () =>
      salonService.saveProfile({ cash_allowed: cash, bank_name: bank.trim(), account_number: number.trim(), account_name: holder.trim() }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["salon-profile"] });
      router.back();
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  const submit = () => {
    setProblem(null);
    if (number.trim() !== "" && !/^\d{10}$/.test(number.trim())) return setProblem("A Nigerian account number has 10 digits.");
    save.mutate();
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScreenHeader title="Till settings" />
      {profile.isPending ? (
        <View style={styles.centre}>
          <ActivityIndicator color={colors.leaf} />
        </View>
      ) : profile.isError ? (
        <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
          <EmptyState icon="alert-circle" title="Couldn't load settings" body={errorMessage(profile.error)} />
          <Button title="Try again" variant="secondary" onPress={() => profile.refetch()} />
        </View>
      ) : (
        <ScrollView contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 16 }} keyboardShouldPersistTaps="handled">
          <View style={[salonStyles.card, { flexDirection: "row", alignItems: "center", gap: 12 }]}>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={salonStyles.itemTitle}>Accept cash at the till</Text>
              <Text style={salonStyles.hint}>Turn off to take only transfer and card.</Text>
            </View>
            <Switch value={cash} onValueChange={setCash} trackColor={{ true: colors.leaf, false: colors.line }} />
          </View>

          <View style={salonStyles.card}>
            <Text style={salonStyles.section}>Account customers pay into</Text>
            <Text style={salonStyles.hint}>
              This is the salon's own account. It shows on the till when a customer pays by transfer. The money goes straight to the salon, not through Check-O.
            </Text>
            <TextField label="Bank name" value={bank} onChangeText={setBank} autoCapitalize="words" />
            <TextField
              label="Account number"
              value={number}
              onChangeText={(t) => setNumber(t.replace(/\D/g, "").slice(0, 10))}
              keyboardType="number-pad"
              maxLength={10}
              placeholder="10 digits"
            />
            <TextField label="Name on the account" value={holder} onChangeText={setHolder} autoCapitalize="words" />
          </View>

          {problem ? (
            <Banner tone="danger" icon="alert-circle">
              {problem}
            </Banner>
          ) : null}
          <Button title="Save" icon="check" loading={save.isPending} onPress={submit} />
        </ScrollView>
      )}
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center" },
});
