import { Feather } from "@expo/vector-icons";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ActivityIndicator, Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { shopsService } from "../services/shops";
import { useCity } from "../store/city";
import { colors, fonts } from "../theme";

/**
 * "Shopping in: Asaba ▾". Tap it to pick another city that has live shops, or
 * go back to "near me". Used on Home and on the search screen.
 */
export function CityChip({ onDark = false, nullLabel = "Near me" }: { onDark?: boolean; nullLabel?: string }) {
  const city = useCity((s) => s.city);
  const [open, setOpen] = useState(false);
  return (
    <>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`Shopping in ${city ?? nullLabel}. Change city`}
        onPress={() => setOpen(true)}
        style={[styles.chip, onDark ? styles.chipDark : styles.chipLight]}
      >
        <Feather name="map" size={14} color={onDark ? colors.saffron : colors.leaf} />
        <Text style={[styles.chipText, { color: onDark ? colors.white : colors.leaf }]} numberOfLines={1}>
          {city ?? nullLabel}
        </Text>
        <Feather name="chevron-down" size={14} color={onDark ? colors.leafSoft : colors.muted} />
      </Pressable>
      <CityPicker visible={open} onClose={() => setOpen(false)} nullLabel={nullLabel} />
    </>
  );
}

function CityPicker({ visible, onClose, nullLabel }: { visible: boolean; onClose: () => void; nullLabel: string }) {
  const insets = useSafeAreaInsets();
  const city = useCity((s) => s.city);
  const setCity = useCity((s) => s.setCity);
  const cities = useQuery({ queryKey: ["shop-cities"], queryFn: shopsService.cities, enabled: visible });

  const choose = (value: string | null) => {
    setCity(value);
    onClose();
  };

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <Pressable style={styles.backdrop} onPress={onClose} accessibilityLabel="Close" />
      <View style={[styles.sheet, { paddingBottom: insets.bottom + 16 }]}>
        <View style={styles.handle} />
        <Text style={styles.heading}>Where do you want to shop?</Text>

        <ScrollView style={{ maxHeight: 380 }}>
          <Option label={nullLabel} note={nullLabel === "Near me" ? "Shops around where you are" : "Search every city"} selected={city === null} onPress={() => choose(null)} />
          {cities.isPending ? (
            <ActivityIndicator color={colors.leaf} style={{ marginVertical: 20 }} />
          ) : cities.isError ? (
            <Text style={styles.note}>Couldn't load the cities. Check your internet and try again.</Text>
          ) : (
            cities.data.map((c) => (
              <Option
                key={c.city}
                label={c.city}
                note={`${c.shops} ${c.shops === 1 ? "shop" : "shops"}`}
                selected={city?.toLowerCase() === c.city.toLowerCase()}
                onPress={() => choose(c.city)}
              />
            ))
          )}
        </ScrollView>

        {city ? (
          <Text style={styles.note}>
            Shops in another city can't be collected from, and delivery between cities isn't available yet.
          </Text>
        ) : null}
      </View>
    </Modal>
  );
}

function Option({ label, note, selected, onPress }: { label: string; note: string; selected: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={({ pressed }) => [styles.option, selected && { backgroundColor: colors.mint }, pressed && { opacity: 0.7 }]}
    >
      <View style={{ flex: 1 }}>
        <Text style={styles.optionLabel}>{label}</Text>
        <Text style={styles.optionNote}>{note}</Text>
      </View>
      {selected ? <Feather name="check" size={20} color={colors.leaf} /> : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  chip: { flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: 12, height: 34, borderRadius: 999, maxWidth: 170 },
  chipDark: { backgroundColor: "rgba(255,255,255,0.14)" },
  chipLight: { backgroundColor: colors.mint },
  chipText: { fontFamily: fonts.bodySemibold, fontSize: 13, flexShrink: 1 },
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.4)" },
  sheet: { backgroundColor: colors.white, borderTopLeftRadius: 24, borderTopRightRadius: 24, paddingHorizontal: 20, paddingTop: 10, gap: 12 },
  handle: { alignSelf: "center", width: 40, height: 4, borderRadius: 2, backgroundColor: colors.line },
  heading: { fontFamily: fonts.displayBold, fontSize: 19, color: colors.ink },
  option: { flexDirection: "row", alignItems: "center", paddingVertical: 12, paddingHorizontal: 12, borderRadius: 14 },
  optionLabel: { fontFamily: fonts.bodyBold, fontSize: 16, color: colors.ink },
  optionNote: { fontFamily: fonts.body, fontSize: 13, color: colors.muted },
  note: { fontFamily: fonts.body, fontSize: 12.5, lineHeight: 18, color: colors.muted },
});
