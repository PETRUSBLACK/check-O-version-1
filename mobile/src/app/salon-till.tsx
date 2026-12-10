import { Feather } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";
import { useMemo, useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ProductPicker } from "../components/productPicker";
import { Chip, ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { methodLabel, PayMethod, salonService, StockItem } from "../services/salon";
import { colors, fonts, naira } from "../theme";

type Line = {
  key: number;
  kind: "service" | "product";
  serviceId?: string;
  name: string;
  price: string;
  qty: string;
  staffId?: string;
  /** Set when the line is a real product from the shop's catalogue, so the sale takes it off the stock. */
  catalogId?: string;
  stock?: number;
};

const num = (s: string) => {
  const n = Number(s.replace(/,/g, ""));
  return Number.isFinite(n) ? n : 0;
};

export default function Till() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();

  const profile = useQuery({ queryKey: ["salon-profile"], queryFn: salonService.profile });
  const staff = useQuery({ queryKey: ["salon-staff"], queryFn: salonService.staff });
  const services = useQuery({ queryKey: ["salon-services"], queryFn: salonService.services });
  // The shelf is optional: if it can't load, a salon can still ring up services.
  const shelf = useQuery({ queryKey: ["shop-stock", "till"], queryFn: () => salonService.stock() });
  const products: StockItem[] = shelf.data ?? [];

  const [customer, setCustomer] = useState("");
  const [lines, setLines] = useState<Line[]>([]);
  const [methods, setMethods] = useState<PayMethod[]>([]);
  const [amounts, setAmounts] = useState<Partial<Record<PayMethod, string>>>({});
  const [reference, setReference] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [counter, setCounter] = useState(1);

  const inCart = useMemo(() => {
    const m: Record<string, number> = {};
    for (const l of lines) if (l.catalogId) m[l.catalogId] = (m[l.catalogId] ?? 0) + Math.max(1, Math.floor(num(l.qty) || 1));
    return m;
  }, [lines]);

  const total = useMemo(() => lines.reduce((sum, l) => sum + num(l.price) * Math.max(1, Math.floor(num(l.qty) || 1)), 0), [lines]);

  const split = methods.length > 1;
  const allocated = split ? methods.reduce((sum, m) => sum + num(amounts[m] ?? ""), 0) : total;
  const left = Math.round((total - allocated) * 100) / 100;

  const save = useMutation({
    mutationFn: () =>
      salonService.record({
        customer_name: customer.trim(),
        lines: lines.map((l) =>
          l.catalogId
            ? { catalog_product: l.catalogId, staff: l.staffId, unit_price: num(l.price).toFixed(2), quantity: Math.max(1, Math.floor(num(l.qty) || 1)) }
            : l.kind === "service"
            ? { service: l.serviceId, staff: l.staffId, unit_price: num(l.price).toFixed(2), quantity: Math.max(1, Math.floor(num(l.qty) || 1)) }
            : { product: l.name.trim(), staff: l.staffId, unit_price: num(l.price).toFixed(2), quantity: Math.max(1, Math.floor(num(l.qty) || 1)) },
        ),
        payments: methods.map((m) => ({
          method: m,
          amount: (split ? num(amounts[m] ?? "") : total).toFixed(2),
          reference: m === "cash" ? "" : reference.trim(),
        })),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["salon-summary"] });
      queryClient.invalidateQueries({ queryKey: ["salon-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["shop-stock"] });
      router.back();
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  if (profile.isPending || staff.isPending || services.isPending) {
    return (
      <View style={styles.centre}>
        <ActivityIndicator color={colors.leaf} />
      </View>
    );
  }
  if (profile.isError || staff.isError || services.isError) {
    return (
      <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
        <EmptyState icon="alert-circle" title="Couldn't open the till" body={errorMessage(profile.error ?? staff.error ?? services.error)} />
        <Button
          title="Try again"
          variant="secondary"
          onPress={() => {
            profile.refetch();
            staff.refetch();
            services.refetch();
          }}
        />
      </View>
    );
  }

  const cashAllowed = profile.data.cash_allowed;
  const allMethods = (["cash", "transfer", "card"] as PayMethod[]).filter((m) => m !== "cash" || cashAllowed);

  const addService = (id: string) => {
    const s = services.data.find((x) => x.id === id);
    if (!s) return;
    // Most days one person does several jobs in a row, so reuse the last person chosen.
    const lastStaff = [...lines].reverse().find((l) => l.staffId)?.staffId;
    setLines((cur) => [...cur, { key: counter, kind: "service", serviceId: s.id, name: s.name, price: String(Number(s.price)), qty: "1", staffId: lastStaff }]);
    setCounter((c) => c + 1);
  };
  const addCatalog = (item: StockItem) => {
    const existing = lines.find((l) => l.catalogId === item.id);
    if (existing) {
      const next = Math.max(1, Math.floor(num(existing.qty) || 1)) + 1;
      if (next > item.stock) return setProblem(`Only ${item.stock} of ${item.name} left.`);
      setProblem(null);
      return setLines((cur) => cur.map((l) => (l.key === existing.key ? { ...l, qty: String(next) } : l)));
    }
    setProblem(null);
    setLines((cur) => [
      ...cur,
      { key: counter, kind: "product", catalogId: item.id, stock: item.stock, name: item.name, price: String(Number(item.price)), qty: "1" },
    ]);
    setCounter((c) => c + 1);
  };
  const addProduct = () => {
    setLines((cur) => [...cur, { key: counter, kind: "product", name: "", price: "", qty: "1" }]);
    setCounter((c) => c + 1);
  };
  const patch = (key: number, change: Partial<Line>) => setLines((cur) => cur.map((l) => (l.key === key ? { ...l, ...change } : l)));
  const drop = (key: number) => setLines((cur) => cur.filter((l) => l.key !== key));

  const toggleMethod = (m: PayMethod) =>
    setMethods((cur) => (cur.includes(m) ? cur.filter((x) => x !== m) : [...cur, m]));

  const submit = () => {
    setProblem(null);
    if (lines.length === 0) return setProblem("Add at least one service or product.");
    for (const l of lines) {
      if (l.kind === "service" && !l.staffId) return setProblem(`Choose who did ${l.name}.`);
      if (l.catalogId && Math.max(1, Math.floor(num(l.qty) || 1)) > (l.stock ?? 0)) return setProblem(`Only ${l.stock} of ${l.name} left.`);
      if (l.kind === "product" && !l.name.trim()) return setProblem("Type the name of the product.");
      if (!(num(l.price) >= 0) || l.price.trim() === "") return setProblem(`Enter the price for ${l.name || "the product"}.`);
    }
    if (methods.length === 0) return setProblem("Choose how the customer paid.");
    if (split && Math.abs(left) > 0.001) return setProblem(`The payments must add up to ${naira(total)}. ${naira(Math.abs(left))} ${left > 0 ? "is still left" : "is too much"}.`);
    save.mutate();
  };

  const showAccount = methods.includes("transfer");
  const p = profile.data;

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior="padding">
      <ScreenHeader title="New sale" />
      <ScrollView
        contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 16 }}
        keyboardShouldPersistTaps="handled"
      >
        {services.data.length === 0 && products.length === 0 ? (
          <Banner tone="warning" icon="alert-triangle">
            You have nothing to sell yet. Add your products under the Products tab, or your services and prices in the Salon tab.
          </Banner>
        ) : null}
        {services.data.length > 0 && staff.data.length === 0 ? (
          <Banner tone="warning" icon="alert-triangle">
            You have no staff yet. Add them first (Salon, then Staff and commission).
          </Banner>
        ) : null}

        <TextField label="Customer name (optional)" value={customer} onChangeText={setCustomer} autoCapitalize="words" />

        {services.data.length > 0 ? (
          <View style={{ gap: 10 }}>
            <Text style={salonStyles.section}>Services</Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
              {services.data.map((s) => (
                <Chip key={s.id} label={`${s.name} ${naira(s.price)}`} onPress={() => addService(s.id)} />
              ))}
            </View>
          </View>
        ) : null}

        <View style={{ gap: 10 }}>
          <Text style={salonStyles.section}>Products</Text>
          <ProductPicker items={products} inCart={inCart} onAdd={addCatalog} />
          <View style={{ flexDirection: "row" }}>
            <Chip label="+ Something not in my list" onPress={addProduct} />
          </View>
        </View>

        {lines.map((l) => (
          <View key={l.key} style={salonStyles.card}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
              {l.kind === "service" || l.catalogId ? (
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={salonStyles.itemTitle}>{l.name}</Text>
                  {l.catalogId ? <Text style={salonStyles.itemMeta}>{l.stock} in stock</Text> : null}
                </View>
              ) : (
                <View style={{ flex: 1 }}>
                  <TextField label="Product" value={l.name} onChangeText={(t) => patch(l.key, { name: t })} placeholder="e.g. Hair cream" />
                </View>
              )}
              <Pressable accessibilityRole="button" accessibilityLabel="Remove" onPress={() => drop(l.key)} hitSlop={10}>
                <Feather name="x" size={22} color={colors.muted} />
              </Pressable>
            </View>

            <View style={{ flexDirection: "row", gap: 10 }}>
              <View style={{ flex: 2 }}>
                <TextField label="Price (₦)" value={l.price} onChangeText={(t) => patch(l.key, { price: t.replace(/[^\d.]/g, "") })} keyboardType="decimal-pad" />
              </View>
              <View style={{ flex: 1 }}>
                <TextField label="How many" value={l.qty} onChangeText={(t) => patch(l.key, { qty: t.replace(/\D/g, "") })} keyboardType="number-pad" />
              </View>
            </View>

            <Text style={styles.small}>{l.kind === "service" ? "Who did it?" : "Sold by (optional)"}</Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
              {l.kind === "product" ? <Chip label="Nobody" selected={!l.staffId} onPress={() => patch(l.key, { staffId: undefined })} /> : null}
              {staff.data.map((s) => (
                <Chip key={s.id} label={s.name} selected={l.staffId === s.id} onPress={() => patch(l.key, { staffId: s.id })} />
              ))}
            </View>
          </View>
        ))}

        <View style={styles.totalBox}>
          <Text style={styles.totalLabel}>Total</Text>
          <Text style={styles.totalAmount}>{naira(total)}</Text>
        </View>

        <View style={{ gap: 10 }}>
          <Text style={salonStyles.section}>How did the customer pay?</Text>
          <Text style={salonStyles.hint}>Tap one. If the customer paid in two ways, tap both and enter each amount.</Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
            {allMethods.map((m) => (
              <Chip key={m} label={methodLabel[m]} selected={methods.includes(m)} onPress={() => toggleMethod(m)} />
            ))}
          </View>
          {!cashAllowed ? <Text style={salonStyles.hint}>Cash is switched off for this till.</Text> : null}

          {split
            ? methods.map((m) => (
                <TextField
                  key={m}
                  label={`${methodLabel[m]} amount (₦)`}
                  value={amounts[m] ?? ""}
                  onChangeText={(t) => setAmounts((cur) => ({ ...cur, [m]: t.replace(/[^\d.]/g, "") }))}
                  keyboardType="decimal-pad"
                />
              ))
            : null}
          {split ? (
            <Text style={[salonStyles.hint, { color: Math.abs(left) < 0.001 ? colors.leaf : colors.red }]}>
              {Math.abs(left) < 0.001 ? "Payments add up." : left > 0 ? `${naira(left)} still to enter.` : `${naira(-left)} too much.`}
            </Text>
          ) : null}

          {showAccount ? (
            <View style={styles.account}>
              <Text style={styles.small}>Customer pays into this account</Text>
              {p.account_number ? (
                <>
                  <Text style={styles.accountNumber}>{p.account_number}</Text>
                  <Text style={salonStyles.itemMeta}>
                    {p.bank_name} · {p.account_name}
                  </Text>
                </>
              ) : (
                <Text style={salonStyles.hint}>Add the salon's account in Till settings so it shows here for customers.</Text>
              )}
            </View>
          ) : null}
          {methods.some((m) => m !== "cash") ? (
            <TextField label="Transfer or POS reference (optional)" value={reference} onChangeText={setReference} />
          ) : null}
        </View>

        {problem ? (
          <Banner tone="danger" icon="alert-circle">
            {problem}
          </Banner>
        ) : null}

        <Button title={`Save sale · ${naira(total)}`} icon="check" loading={save.isPending} onPress={submit} />
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.sand },
  small: { fontFamily: fonts.bodySemibold, fontSize: 13, color: colors.muted },
  totalBox: { backgroundColor: colors.forest, borderRadius: 18, padding: 16, flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
  totalLabel: { fontFamily: fonts.bodySemibold, fontSize: 15, color: colors.leafSoft },
  totalAmount: { fontFamily: fonts.display, fontSize: 28, color: colors.white },
  account: { backgroundColor: colors.mint, borderRadius: 16, padding: 14, gap: 4 },
  accountNumber: { fontFamily: fonts.display, fontSize: 26, color: colors.ink, letterSpacing: 1 },
});
