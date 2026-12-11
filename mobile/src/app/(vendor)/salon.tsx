import { Feather } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Banner, Button, EmptyState } from "../../components/ui";
import { salonStyles } from "../../components/salonUi";
import { errorMessage } from "../../config/api";
import { useStatusBar } from "../../hooks/useStatusBar";
import { isSalonCategory, Job, methodLabel, PayMethod, salonService } from "../../services/salon";
import { vendorService } from "../../services/vendor";
import { colors, fonts, naira } from "../../theme";

const time = (iso: string) => new Date(iso).toLocaleTimeString("en-NG", { hour: "2-digit", minute: "2-digit" });

export default function Salon() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();
  const summary = useQuery({ queryKey: ["salon-summary"], queryFn: () => salonService.summary() });
  const jobs = useQuery({ queryKey: ["salon-jobs"], queryFn: () => salonService.jobs() });
  const shops = useQuery({ queryKey: ["my-shops"], queryFn: vendorService.myShops });
  const isSalon = (shops.data ?? []).some((s) => isSalonCategory(s.category));

  const [voiding, setVoiding] = useState<Job | null>(null);
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  const doVoid = useMutation({
    mutationFn: () => salonService.voidJob(voiding!.id, reason.trim()),
    onSuccess: () => {
      setVoiding(null);
      setReason("");
      setProblem(null);
      queryClient.invalidateQueries({ queryKey: ["salon-summary"] });
      queryClient.invalidateQueries({ queryKey: ["salon-jobs"] });
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  if (summary.isPending || jobs.isPending) {
    return (
      <View style={styles.centre}>
        <ActivityIndicator color={colors.leaf} />
      </View>
    );
  }

  if (summary.isError || jobs.isError) {
    return (
      <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
        <EmptyState
          icon="alert-circle"
          title="Couldn't open your till"
          body={errorMessage(summary.error ?? jobs.error)}
        />
        <Button
          title="Try again"
          variant="secondary"
          onPress={() => {
            summary.refetch();
            jobs.refetch();
          }}
        />
      </View>
    );
  }

  const day = summary.data;
  const list = jobs.data;
  const refreshing = (summary.isFetching || jobs.isFetching) && !summary.isPending;

  return (
    <>
      <ScrollView
        style={{ flex: 1, backgroundColor: colors.sand }}
        contentContainerStyle={{ paddingTop: insets.top + 20, paddingHorizontal: 20, paddingBottom: 40, gap: 16 }}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => {
              summary.refetch();
              jobs.refetch();
            }}
            tintColor={colors.leaf}
          />
        }
      >
        <Text style={styles.title}>{isSalon ? "Salon" : "Till"}</Text>

        <Button title="New sale" icon="plus" onPress={() => router.push("/salon-till")} />

        {(day.low_stock ?? 0) > 0 ? (
          <Pressable accessibilityRole="button" onPress={() => router.push("/shop-stock?low=1")}>
            <Banner tone="warning" icon="alert-triangle">
              {day.low_stock === 1 ? "1 item is" : `${day.low_stock} items are`} running low. Tap to see what to restock.
            </Banner>
          </Pressable>
        ) : null}

        <View style={styles.hero}>
          <Text style={styles.heroLabel}>Today's takings</Text>
          <Text style={styles.heroAmount}>{naira(day.total)}</Text>
          <Text style={styles.heroNote}>
            {day.jobs} {day.jobs === 1 ? "sale" : "sales"} today
          </Text>
        </View>

        <View style={styles.row}>
          {(["cash", "transfer", "card"] as PayMethod[]).map((m) => (
            <View key={m} style={[styles.small, { flex: 1 }]}>
              <Text style={styles.smallLabel}>{methodLabel[m]}</Text>
              <Text style={styles.smallAmount}>{naira(day.by_method[m])}</Text>
            </View>
          ))}
        </View>

        <View style={styles.row}>
          <View style={[styles.small, { flex: 1 }]}>
            <Text style={styles.smallLabel}>Owed to staff</Text>
            <Text style={styles.smallAmount}>{naira(day.commission_owed_to_staff)}</Text>
          </View>
          <View style={[styles.small, { flex: 1 }]}>
            <Text style={styles.smallLabel}>{isSalon ? "Salon keeps" : "Shop keeps"}</Text>
            <Text style={styles.smallAmount}>{naira(day.salon_keeps)}</Text>
          </View>
        </View>

        {day.staff.length > 0 ? (
          <View style={{ gap: 10 }}>
            <Text style={salonStyles.section}>By staff today</Text>
            {day.staff.map((s) => (
              <View key={s.staff} style={salonStyles.rowItem}>
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={salonStyles.itemTitle}>{s.name}</Text>
                  <Text style={salonStyles.itemMeta}>Sales {naira(s.sales)}</Text>
                </View>
                <View style={{ alignItems: "flex-end" }}>
                  <Text style={salonStyles.itemAmount}>{naira(s.commission)}</Text>
                  <Text style={salonStyles.itemMeta}>commission</Text>
                </View>
              </View>
            ))}
          </View>
        ) : null}

        <View style={{ gap: 10 }}>
          <Text style={salonStyles.section}>Today's sales</Text>
          {list.length === 0 ? (
            <EmptyState icon="shopping-bag" title="No sales yet today" body="Tap New sale when a customer pays." />
          ) : (
            list.map((j) => {
              const voided = j.status === "void";
              const who = Array.from(new Set(j.lines.map((l) => l.staff_name).filter(Boolean))).join(", ");
              return (
                <View key={j.id} style={[salonStyles.card, voided && { opacity: 0.55 }]}>
                  <View style={{ flexDirection: "row", gap: 10 }}>
                    <View style={{ flex: 1, gap: 2 }}>
                      <Text style={salonStyles.itemTitle}>
                        {j.customer_name || "Customer"} · {time(j.created_at)}
                      </Text>
                      <Text style={salonStyles.itemMeta}>
                        {j.lines.map((l) => l.description).join(", ")}
                        {who ? ` · ${who}` : ""}
                      </Text>
                      <Text style={salonStyles.itemMeta}>
                        {j.payments.map((p) => `${methodLabel[p.method]} ${naira(p.amount)}`).join(" + ")}
                      </Text>
                    </View>
                    <Text style={[salonStyles.itemAmount, voided && { textDecorationLine: "line-through" }]}>
                      {naira(j.total)}
                    </Text>
                  </View>
                  {voided ? (
                    <Text style={[salonStyles.itemMeta, { color: colors.red }]}>Voided: {j.void_reason}</Text>
                  ) : (
                    <Pressable onPress={() => setVoiding(j)} hitSlop={8} accessibilityRole="button">
                      <Text style={styles.voidLink}>Void this sale</Text>
                    </Pressable>
                  )}
                </View>
              );
            })
          )}
        </View>

        <View style={{ gap: 10 }}>
          <Text style={salonStyles.section}>Stock</Text>
          <MenuRow icon="package" label="Stock, restock and counts" onPress={() => router.push("/shop-stock")} />
        </View>

        <View style={{ gap: 10 }}>
          <Text style={salonStyles.section}>Money</Text>
          <MenuRow icon="lock" label="Close the day (count the cash)" onPress={() => router.push("/salon-close")} />
          <MenuRow icon="send" label="Staff pay" onPress={() => router.push("/salon-pay")} />
          <MenuRow icon="file-text" label="Expenses" onPress={() => router.push("/salon-expenses")} />
          <MenuRow icon="bar-chart-2" label="Profit report" onPress={() => router.push("/salon-report")} />
        </View>

        <View style={{ gap: 10 }}>
          <Text style={salonStyles.section}>Set up</Text>
          <MenuRow icon="users" label="Staff and commission" onPress={() => router.push("/salon-staff")} />
          <MenuRow icon="monitor" label="Front desk (receptionist login)" onPress={() => router.push("/salon-frontdesk")} />
          {isSalon ? <MenuRow icon="scissors" label="Services and prices" onPress={() => router.push("/salon-services")} /> : null}
          <MenuRow icon="settings" label="Till settings" onPress={() => router.push("/salon-settings")} />
          <MenuRow icon="activity" label="Activity trail" onPress={() => router.push("/salon-activity")} />
        </View>
      </ScrollView>

      <Modal visible={!!voiding} transparent animationType="fade" onRequestClose={() => setVoiding(null)}>
        <KeyboardAvoidingView style={styles.backdrop} behavior="padding">
          <View style={styles.sheet}>
            <Text style={salonStyles.section}>Void this sale?</Text>
            <Text style={salonStyles.hint}>
              It stays on record, marked as voided, and no longer counts in today's takings or in staff commission.
              {voiding ? ` (${naira(voiding.total)})` : ""}
            </Text>
            <TextInput
              value={reason}
              onChangeText={setReason}
              placeholder="Why? For example: wrong customer"
              placeholderTextColor="#8A938E"
              style={styles.reason}
              accessibilityLabel="Reason for voiding"
            />
            {problem ? (
              <Banner tone="danger" icon="alert-circle">
                {problem}
              </Banner>
            ) : null}
            <Button
              title="Void sale"
              variant="danger"
              loading={doVoid.isPending}
              onPress={() => {
                setProblem(null);
                if (!reason.trim()) return setProblem("Say why you are voiding it.");
                doVoid.mutate();
              }}
            />
            <Button
              title="Keep it"
              variant="secondary"
              onPress={() => {
                setVoiding(null);
                setReason("");
                setProblem(null);
              }}
            />
          </View>
        </KeyboardAvoidingView>
      </Modal>
    </>
  );
}

function MenuRow({ icon, label, onPress }: { icon: keyof typeof Feather.glyphMap; label: string; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={salonStyles.rowItem}>
      <Feather name={icon} size={20} color={colors.leaf} />
      <Text style={[salonStyles.itemTitle, { flex: 1 }]}>{label}</Text>
      <Feather name="chevron-right" size={20} color={colors.muted} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.sand },
  title: { fontFamily: fonts.display, fontSize: 28, color: colors.ink, letterSpacing: 0.5 },
  hero: { backgroundColor: colors.forest, borderRadius: 20, padding: 20, gap: 4 },
  heroLabel: { fontFamily: fonts.bodySemibold, fontSize: 14, color: colors.leafSoft },
  heroAmount: { fontFamily: fonts.display, fontSize: 36, color: colors.white },
  heroNote: { fontFamily: fonts.body, fontSize: 13.5, lineHeight: 19, color: colors.leafSoft },
  row: { flexDirection: "row", gap: 10 },
  small: { backgroundColor: colors.white, borderRadius: 16, borderWidth: 1, borderColor: colors.line, padding: 12, gap: 4 },
  smallLabel: { fontFamily: fonts.bodySemibold, fontSize: 12.5, color: colors.muted },
  smallAmount: { fontFamily: fonts.bodyBold, fontSize: 16, color: colors.ink },
  voidLink: { fontFamily: fonts.bodySemibold, fontSize: 13.5, color: colors.red },
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.45)", justifyContent: "center", padding: 20 },
  sheet: { backgroundColor: colors.white, borderRadius: 20, padding: 18, gap: 12 },
  reason: {
    borderWidth: 1.5,
    borderColor: colors.line,
    borderRadius: 14,
    paddingHorizontal: 14,
    height: 50,
    fontFamily: fonts.body,
    fontSize: 15.5,
    color: colors.ink,
  },
});
