import { Feather } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";
import { useMemo, useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ProductPicker } from "../components/productPicker";
import { Chip, ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { methodLabel, PayMethod, salonService, StockItem } from "../services/salon";
import { colors, fonts, naira } from "../theme";

type Row = { item: StockItem; qty: number };

/**
 * A staff member rings up a sale: products at the shop's prices, one way of paying.
 * They cannot change a price or see what the goods cost; the owner can do both.
 */
export default function StaffSell() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();
  const catalog = useQuery({ queryKey: ["salon-my-catalog"], queryFn: () => salonService.myCatalog() });

  const [rows, setRows] = useState<Row[]>([]);
  const [customer, setCustomer] = useState("");
  const [method, setMethod] = useState<PayMethod | null>(null);
  const [reference, setReference] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<{ total: string } | null>(null);

  const total = useMemo(() => rows.reduce((sum, r) => sum + Number(r.item.price) * r.qty, 0), [rows]);
  const inCart = useMemo(() => Object.fromEntries(rows.map((r) => [r.item.id, r.qty])), [rows]);

  const save = useMutation({
    mutationFn: () =>
      salonService.mySell({
        customer_name: customer.trim(),
        lines: rows.map((r) => ({ catalog_product: r.item.id, quantity: r.qty })),
        payments: [{ method: method!, amount: total.toFixed(2), reference: method === "cash" ? "" : reference.trim() }],
      }),
    onSuccess: (job) => {
      setReceipt({ total: job.total });
      queryClient.invalidateQueries({ queryKey: ["salon-my"] });
      queryClient.invalidateQueries({ queryKey: ["salon-my-catalog"] });
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  const add = (item: StockItem) => {
    setProblem(null);
    setRows((cur) => {
      const found = cur.find((r) => r.item.id === item.id);
      if (!found) return [...cur, { item, qty: 1 }];
      if (found.qty + 1 > item.stock) {
        setProblem(`Only ${item.stock} of ${item.name} left.`);
        return cur;
      }
      return cur.map((r) => (r.item.id === item.id ? { ...r, qty: r.qty + 1 } : r));
    });
  };
  const change = (id: string, by: number) =>
    setRows((cur) =>
      cur
        .map((r) => (r.item.id === id ? { ...r, qty: Math.min(r.item.stock, r.qty + by) } : r))
        .filter((r) => r.qty > 0),
    );

  const submit = () => {
    setProblem(null);
    if (rows.length === 0) return setProblem("Add at least one product.");
    if (!method) return setProblem("Choose how the customer paid.");
    save.mutate();
  };

  if (receipt) {
    return (
      <View style={[styles.centre, { paddingHorizontal: 24, gap: 16 }]}>
        <View style={styles.tick}>
          <Feather name="check" size={36} color={colors.white} />
        </View>
        <Text style={styles.doneTitle}>Sale recorded</Text>
        <Text style={styles.doneAmount}>{naira(receipt.total)}</Text>
        <Button
          title="Another sale"
          icon="plus"
          onPress={() => {
            setReceipt(null);
            setRows([]);
            setCustomer("");
            setMethod(null);
            setReference("");
          }}
        />
        <Button title="Done" variant="secondary" onPress={() => router.back()} />
      </View>
    );
  }

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior="padding">
      <ScreenHeader title="New sale" />
      <ScrollView contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 16 }} keyboardShouldPersistTaps="handled">
        {catalog.isPending ? (
          <ActivityIndicator color={colors.leaf} style={{ marginTop: 30 }} />
        ) : catalog.isError ? (
          <View style={{ gap: 12 }}>
            <EmptyState icon="alert-circle" title="Couldn't load the products" body={errorMessage(catalog.error)} />
            <Button title="Try again" variant="secondary" onPress={() => catalog.refetch()} />
          </View>
        ) : (
          <>
            <ProductPicker items={catalog.data} inCart={inCart} onAdd={add} />

            {rows.length > 0 ? (
              <View style={{ gap: 10 }}>
                <Text style={salonStyles.section}>This sale</Text>
                {rows.map((r) => (
                  <View key={r.item.id} style={salonStyles.rowItem}>
                    <View style={{ flex: 1, gap: 2 }}>
                      <Text style={salonStyles.itemTitle}>{r.item.name}</Text>
                      <Text style={salonStyles.itemMeta}>{naira(r.item.price)} each</Text>
                    </View>
                    <Pressable accessibilityRole="button" accessibilityLabel={`Fewer ${r.item.name}`} onPress={() => change(r.item.id, -1)} hitSlop={8}>
                      <Feather name="minus-circle" size={26} color={colors.leaf} />
                    </Pressable>
                    <Text style={styles.qty}>{r.qty}</Text>
                    <Pressable accessibilityRole="button" accessibilityLabel={`More ${r.item.name}`} onPress={() => add(r.item)} hitSlop={8}>
                      <Feather name="plus-circle" size={26} color={colors.leaf} />
                    </Pressable>
                  </View>
                ))}
              </View>
            ) : null}

            <View style={styles.totalBox}>
              <Text style={styles.totalLabel}>Total</Text>
              <Text style={styles.totalAmount}>{naira(total)}</Text>
            </View>

            <TextField label="Customer name (optional)" value={customer} onChangeText={setCustomer} autoCapitalize="words" />

            <View style={{ gap: 10 }}>
              <Text style={salonStyles.section}>How did the customer pay?</Text>
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                {(["cash", "transfer", "card"] as PayMethod[]).map((m) => (
                  <Chip key={m} label={methodLabel[m]} selected={method === m} onPress={() => setMethod(m)} />
                ))}
              </View>
              <Text style={salonStyles.hint}>If the customer pays in two ways, ask the owner to ring up the sale.</Text>
              {method && method !== "cash" ? <TextField label="Transfer or POS reference (optional)" value={reference} onChangeText={setReference} /> : null}
            </View>

            {problem ? <Banner tone="danger" icon="alert-circle">{problem}</Banner> : null}

            <Button title={`Save sale · ${naira(total)}`} icon="check" loading={save.isPending} onPress={submit} />
          </>
        )}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.sand },
  qty: { fontFamily: fonts.bodyBold, fontSize: 17, color: colors.ink, minWidth: 24, textAlign: "center" },
  totalBox: { backgroundColor: colors.forest, borderRadius: 18, padding: 16, flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
  totalLabel: { fontFamily: fonts.bodySemibold, fontSize: 15, color: colors.leafSoft },
  totalAmount: { fontFamily: fonts.display, fontSize: 28, color: colors.white },
  tick: { width: 72, height: 72, borderRadius: 36, backgroundColor: colors.leaf, alignItems: "center", justifyContent: "center" },
  doneTitle: { fontFamily: fonts.displayBold, fontSize: 22, color: colors.ink },
  doneAmount: { fontFamily: fonts.display, fontSize: 34, color: colors.ink },
});
