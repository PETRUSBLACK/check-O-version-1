import { Feather } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { salonService } from "../services/salon";
import { colors } from "../theme";

export default function SalonStaff() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();
  const staff = useQuery({ queryKey: ["salon-staff"], queryFn: salonService.staff });
  const [name, setName] = useState("");
  const [role, setRole] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  const add = useMutation({
    mutationFn: () => salonService.addStaff({ name: name.trim(), role: role.trim() }),
    onSuccess: (created) => {
      setName("");
      setRole("");
      queryClient.invalidateQueries({ queryKey: ["salon-staff"] });
      // Commission is the next thing the owner must set, so go straight there.
      router.push({ pathname: "/salon-staff-edit", params: { id: created.id } });
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScreenHeader title="Staff" />
      {staff.isPending ? (
        <View style={styles.centre}>
          <ActivityIndicator color={colors.leaf} />
        </View>
      ) : staff.isError ? (
        <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
          <EmptyState icon="alert-circle" title="Couldn't load your staff" body={errorMessage(staff.error)} />
          <Button title="Try again" variant="secondary" onPress={() => staff.refetch()} />
        </View>
      ) : (
        <ScrollView
          contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 14 }}
          keyboardShouldPersistTaps="handled"
          refreshControl={<RefreshControl refreshing={staff.isFetching} onRefresh={() => staff.refetch()} tintColor={colors.leaf} />}
        >
          <Text style={salonStyles.hint}>Tap a person to set their commission. Each person gets their own rate.</Text>

          {staff.data.length === 0 ? (
            <EmptyState icon="users" title="No staff yet" body="Add the first person below." />
          ) : (
            staff.data.map((s) => (
              <Pressable
                key={s.id}
                accessibilityRole="button"
                onPress={() => router.push({ pathname: "/salon-staff-edit", params: { id: s.id } })}
                style={salonStyles.rowItem}
              >
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={salonStyles.itemTitle}>{s.name}</Text>
                  <Text style={salonStyles.itemMeta}>{s.role || "Staff"}</Text>
                </View>
                <Feather name="chevron-right" size={20} color={colors.muted} />
              </Pressable>
            ))
          )}

          <View style={salonStyles.card}>
            <Text style={salonStyles.section}>Add a staff member</Text>
            <TextField label="Name" value={name} onChangeText={setName} autoCapitalize="words" />
            <TextField label="Role (optional)" value={role} onChangeText={setRole} placeholder="Stylist, Barber, Braider" autoCapitalize="words" />
            {problem ? (
              <Banner tone="danger" icon="alert-circle">
                {problem}
              </Banner>
            ) : null}
            <Button
              title="Add and set commission"
              icon="user-plus"
              loading={add.isPending}
              onPress={() => {
                setProblem(null);
                if (!name.trim()) return setProblem("Type the person's name.");
                add.mutate();
              }}
            />
          </View>
        </ScrollView>
      )}
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center" },
});
