import { Feather } from "@expo/vector-icons";
import { useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import { StockItem } from "../services/salon";
import { colors, fonts, naira } from "../theme";
import { salonStyles } from "./salonUi";

/**
 * Search the shop's products and tap one to add it to a sale.
 * Shows how many are left, and will not let a sold-out item be added.
 */
export function ProductPicker({
  items,
  inCart,
  onAdd,
}: {
  items: StockItem[];
  /** How many of each product are already on the sale, so the stock left shown is honest. */
  inCart: Record<string, number>;
  onAdd: (item: StockItem) => void;
}) {
  const [q, setQ] = useState("");
  const needle = q.trim().toLowerCase();
  const shown = (needle ? items.filter((i) => i.name.toLowerCase().includes(needle)) : items).slice(0, 30);

  return (
    <View style={{ gap: 10 }}>
      <View style={styles.search}>
        <Feather name="search" size={18} color={colors.muted} />
        <TextInput
          value={q}
          onChangeText={setQ}
          placeholder="Search your products"
          placeholderTextColor="#8A938E"
          style={styles.input}
          accessibilityLabel="Search products"
          autoCorrect={false}
        />
        {q ? (
          <Pressable accessibilityRole="button" accessibilityLabel="Clear search" onPress={() => setQ("")} hitSlop={10}>
            <Feather name="x" size={18} color={colors.muted} />
          </Pressable>
        ) : null}
      </View>

      {items.length === 0 ? (
        <Text style={salonStyles.hint}>You have no products yet. Add them under the Products tab, then they appear here.</Text>
      ) : shown.length === 0 ? (
        <Text style={salonStyles.hint}>No product matches "{q}".</Text>
      ) : (
        shown.map((i) => {
          const left = i.stock - (inCart[i.id] ?? 0);
          const out = left <= 0;
          return (
            <Pressable
              key={i.id}
              accessibilityRole="button"
              accessibilityLabel={`Add ${i.name}`}
              accessibilityState={{ disabled: out }}
              disabled={out}
              onPress={() => onAdd(i)}
              style={[salonStyles.rowItem, out && { opacity: 0.45 }]}
            >
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={salonStyles.itemTitle}>{i.name}</Text>
                <Text style={[salonStyles.itemMeta, i.is_low && !out && { color: colors.red }]}>
                  {out ? "None left" : `${left} left`}
                  {i.is_low && !out ? " · running low" : ""}
                </Text>
              </View>
              <Text style={salonStyles.itemAmount}>{naira(i.price)}</Text>
              <Feather name="plus-circle" size={22} color={out ? colors.muted : colors.leaf} />
            </Pressable>
          );
        })
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  search: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: colors.white,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: colors.line,
    paddingHorizontal: 12,
    minHeight: 48,
  },
  input: { flex: 1, fontFamily: fonts.body, fontSize: 15.5, color: colors.ink, paddingVertical: 10 },
});
