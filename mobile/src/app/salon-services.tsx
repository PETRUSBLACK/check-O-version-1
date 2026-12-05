import { Feather } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ActivityIndicator, Alert, KeyboardAvoidingView, Platform, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { SalonServiceItem, salonService } from "../services/salon";
import { colors, naira } from "../theme";

export default function SalonServices() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();
  const services = useQuery({ queryKey: ["salon-services"], queryFn: salonService.services });

  const [editing, setEditing] = useState<SalonServiceItem | null>(null);
  const [name, setName] = useState("");
  const [price, setPrice] = useState("");
  const [minutes, setMinutes] = useState("60");
  const [problem, setProblem] = useState<string | null>(null);

  const reset = () => {
    setEditing(null);
    setName("");
    setPrice("");
    setMinutes("60");
    setProblem(null);
  };

  const refresh = () => queryClient.invalidateQueries({ queryKey: ["salon-services"] });

  const save = useMutation({
    mutationFn: () => {
      const body = { name: name.trim(), price: Number(price).toFixed(2), duration_minutes: Math.max(1, Number(minutes) || 60) };
      return editing ? salonService.saveService(editing.id, body) : salonService.addService(body);
    },
    onSuccess: () => {
      reset();
      refresh();
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  const remove = useMutation({
    mutationFn: (id: string) => salonService.removeService(id),
    onSuccess: () => {
      reset();
      refresh();
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  const submit = () => {
    setProblem(null);
    if (!name.trim()) return setProblem("Type the name of the service.");
    if (price.trim() === "" || Number(price) < 0) return setProblem("Enter the price.");
    save.mutate();
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScreenHeader title="Services" />
      {services.isPending ? (
        <View style={styles.centre}>
          <ActivityIndicator color={colors.leaf} />
        </View>
      ) : services.isError ? (
        <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
          <EmptyState icon="alert-circle" title="Couldn't load your services" body={errorMessage(services.error)} />
          <Button title="Try again" variant="secondary" onPress={() => services.refetch()} />
        </View>
      ) : (
        <ScrollView
          contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 14 }}
          keyboardShouldPersistTaps="handled"
          refreshControl={<RefreshControl refreshing={services.isFetching} onRefresh={() => services.refetch()} tintColor={colors.leaf} />}
        >
          {services.data.length === 0 ? (
            <EmptyState icon="scissors" title="No services yet" body="Add what you charge for, like Braids or Haircut." />
          ) : (
            services.data.map((s) => (
              <Pressable
                key={s.id}
                accessibilityRole="button"
                onPress={() => {
                  setEditing(s);
                  setName(s.name);
                  setPrice(String(Number(s.price)));
                  setMinutes(String(s.duration_minutes));
                  setProblem(null);
                }}
                style={[salonStyles.rowItem, editing?.id === s.id && { borderColor: colors.leaf, borderWidth: 2 }]}
              >
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={salonStyles.itemTitle}>{s.name}</Text>
                  <Text style={salonStyles.itemMeta}>{s.duration_minutes} minutes</Text>
                </View>
                <Text style={salonStyles.itemAmount}>{naira(s.price)}</Text>
                <Feather name="edit-2" size={18} color={colors.muted} />
              </Pressable>
            ))
          )}

          <View style={salonStyles.card}>
            <Text style={salonStyles.section}>{editing ? `Change ${editing.name}` : "Add a service"}</Text>
            <TextField label="Name" value={name} onChangeText={setName} placeholder="e.g. Braids" autoCapitalize="words" />
            <View style={{ flexDirection: "row", gap: 10 }}>
              <View style={{ flex: 1 }}>
                <TextField label="Price (₦)" value={price} onChangeText={(t) => setPrice(t.replace(/[^\d.]/g, ""))} keyboardType="decimal-pad" />
              </View>
              <View style={{ flex: 1 }}>
                <TextField label="Minutes" value={minutes} onChangeText={(t) => setMinutes(t.replace(/\D/g, ""))} keyboardType="number-pad" />
              </View>
            </View>
            {problem ? (
              <Banner tone="danger" icon="alert-circle">
                {problem}
              </Banner>
            ) : null}
            <Button title={editing ? "Save changes" : "Add service"} icon="check" loading={save.isPending} onPress={submit} />
            {editing ? (
              <>
                <Button title="Cancel" variant="secondary" onPress={reset} />
                <Button
                  title="Remove this service"
                  variant="danger"
                  loading={remove.isPending}
                  onPress={() =>
                    Alert.alert("Remove " + editing.name + "?", "It won't appear in the till any more. Past sales stay on record.", [
                      { text: "Keep", style: "cancel" },
                      { text: "Remove", style: "destructive", onPress: () => remove.mutate(editing.id) },
                    ])
                  }
                />
              </>
            ) : null}
          </View>
        </ScrollView>
      )}
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center" },
});
