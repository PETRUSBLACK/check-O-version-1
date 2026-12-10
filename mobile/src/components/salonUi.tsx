import { Feather } from "@expo/vector-icons";
import { router } from "expo-router";
import { ReactNode, useEffect, useState } from "react";
import { KeyboardAvoidingView, Modal, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Banner, Button } from "./ui";
import { colors, fonts } from "../theme";

/** Back arrow and a title, the same header as the bank details screen. */
export function ScreenHeader({ title, right }: { title: string; right?: ReactNode }) {
  const insets = useSafeAreaInsets();
  return (
    <View style={[styles.header, { paddingTop: insets.top + 12 }]}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="Back"
        onPress={() => (router.canGoBack() ? router.back() : router.replace("/(vendor)/salon"))}
        style={styles.back}
      >
        <Feather name="arrow-left" size={20} color={colors.ink} />
      </Pressable>
      <Text style={styles.title}>{title}</Text>
      {right}
    </View>
  );
}

/** A tappable pill, used for choosing staff, services and payment methods. */
export function Chip({
  label,
  selected,
  onPress,
}: {
  label: string;
  selected?: boolean;
  onPress?: () => void;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: !!selected }}
      onPress={onPress}
      style={[styles.chip, selected && { backgroundColor: colors.leaf, borderColor: colors.leaf }]}
    >
      <Text style={[styles.chipText, selected && { color: colors.white }]}>{label}</Text>
    </Pressable>
  );
}

/** Asks for a reason before something is voided. Android has no built-in prompt box. */
export function ReasonModal({
  visible,
  title,
  body,
  confirm,
  busy,
  problem,
  onConfirm,
  onCancel,
}: {
  visible: boolean;
  title: string;
  body: string;
  confirm: string;
  busy?: boolean;
  problem?: string | null;
  onConfirm: (reason: string) => void;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState("");
  useEffect(() => {
    if (!visible) setReason("");
  }, [visible]);
  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onCancel}>
      <KeyboardAvoidingView style={styles.backdrop} behavior="padding">
        <View style={styles.sheet}>
          <Text style={salonStyles.section}>{title}</Text>
          <Text style={salonStyles.hint}>{body}</Text>
          <TextInput
            value={reason}
            onChangeText={setReason}
            placeholder="Why? For example: entered by mistake"
            placeholderTextColor="#8A938E"
            style={styles.reason}
            accessibilityLabel="Reason"
          />
          {problem ? (
            <Banner tone="danger" icon="alert-circle">
              {problem}
            </Banner>
          ) : null}
          <Button title={confirm} variant="danger" loading={busy} onPress={() => onConfirm(reason.trim())} />
          <Button
            title="Keep it"
            variant="secondary"
            onPress={() => {
              setReason("");
              onCancel();
            }}
          />
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

export const salonStyles = StyleSheet.create({
  section: { fontFamily: fonts.displayBold, fontSize: 17, color: colors.ink },
  card: {
    backgroundColor: colors.white,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: colors.line,
    padding: 14,
    gap: 10,
  },
  rowItem: {
    backgroundColor: colors.white,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: colors.line,
    padding: 14,
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
  },
  itemTitle: { fontFamily: fonts.bodySemibold, fontSize: 15.5, color: colors.ink },
  itemMeta: { fontFamily: fonts.body, fontSize: 13, color: colors.muted },
  itemAmount: { fontFamily: fonts.bodyBold, fontSize: 15.5, color: colors.ink },
  hint: { fontFamily: fonts.body, fontSize: 13.5, lineHeight: 19, color: colors.muted },
});

const styles = StyleSheet.create({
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
  chip: {
    minHeight: 40,
    paddingHorizontal: 14,
    borderRadius: 20,
    borderWidth: 1.5,
    borderColor: colors.line,
    backgroundColor: colors.white,
    alignItems: "center",
    justifyContent: "center",
  },
  chipText: { fontFamily: fonts.bodySemibold, fontSize: 14, color: colors.ink },
});
