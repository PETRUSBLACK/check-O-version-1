import { Feather } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";
import { useMemo, useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ProductPicker } from "../components/productPicker";
import { WebFrame } from "../components/WebFrame";
import { Chip, ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { methodLabel, PayMethod, salonService, StockItem } from "../services/salon";
import { colors, fonts, naira } from "../theme";

type Line = {
  key: number;
  kind: "service" | "product";
  id: string;
  name: string;
  price: number;
  qty: number;
  staffId?: string;
  stock?: number;
};

const METHODS: PayMethod[] = ["cash", "transfer", "card"];

/**
 * The receptionist rings up a sale at the listed prices and says who did the work.
 * There is no price box, no discount, and no commission anywhere on this screen.
 */
export default function DeskSell() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();
  const home = useQuery({ queryKey: ["salon-desk"], queryFn: salonService.deskHome });
  const staff = useQuery({ queryKey: ["salon-desk-staff"], queryFn: salonService.deskStaff });
  const services = useQuery({ queryKey: ["salon-desk-services"], queryFn: salonService.deskServices });
  const catalog = useQuery({ queryKey: ["salon-desk-catalog"], queryFn: salonService.deskCatalog });

  const [lines, setLines] = useState<Line[]>([]);
  const [counter, setCounter] = useState(1);
  const [customer, setCustomer] = useState("");
  const [methods, setMethods] = useState<PayMethod[]>([]);
  const [amounts, setAmounts] = useState<Partial<Record<PayMethod, string>>>({});
  const [reference, setReference] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<string | null>(null);

  const total = useMemo(() => lines.reduce((sum, l) => sum + l.price * l.qty, 0), [lines]);
  const inCart = useMemo(() => {
    const m: Record<string, number> = {};
    for (const l of lines) if (l.kind === "product") m[l.id] = (m[l.id] ?? 0) + l.qty;
    return m;
  }, [lines]);
  const allowedMethods = METHODS.filter((m) => m !== "cash" || home.data?.cash_allowed !== false);

  const paymentList = (): { method: PayMethod; amount: string; reference?: string }[] =>
    methods.map((m) => ({
      method: m,
      amount: (methods.length === 1 ? total : Number(amounts[m] || 0)).toFixed(2),
      reference: m === "cash" ? "" : reference.trim(),
    }));

  const save = useMutation({
    mutationFn: () =>
      salonService.deskSell({
        customer_name: customer.trim(),
        lines: lines.map((l) =>
          l.kind === "service"
            ? { service: l.id, staff: l.staffId, quantity: l.qty }
            : { catalog_product: l.id, staff: l.staffId, quantity: l.qty },
        ),
        payments: paymentList(),
      }),
    onSuccess: (job) => {
      setReceipt(job.total);
      queryClient.invalidateQueries({ queryKey: ["salon-desk"] });
      queryClient.invalidateQueries({ queryKey: ["salon-desk-sales"] });
      queryClient.invalidateQueries({ queryKey: ["salon-desk-catalog"] });
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  const addService = (id: string, name: string, price: string) => {
    setProblem(null);
    setLines((cur) => [...cur, { key: counter, kind: "service", id, name, price: Number(price), qty: 1 }]);
    setCounter((c) => c + 1);
  };
  const addProduct = (item: StockItem) => {
    setProblem(null);
    setLines((cur) => {
      const found = cur.find((l) => l.kind === "product" && l.id === item.id);
      if (!found) return [...cur, { key: counter, kind: "product", id: item.id, name: item.name, price: Number(item.price), qty: 1, stock: item.stock }];
      if (found.qty + 1 > item.stock) {
        setProblem(`Only ${item.stock} of ${item.name} left.`);
        return cur;
      }
      return cur.map((l) => (l.key === found.key ? { ...l, qty: l.qty + 1 } : l));
    });
    setCounter((c) => c + 1);
  };
  const change = (key: number, by: number) =>
    setLines((cur) =>
      cur
        .map((l) => (l.key === key ? { ...l, qty: Math.min(l.stock ?? 99, l.qty + by) } : l))
        .filter((l) => l.qty > 0),
    );
  const setStaff = (key: number, staffId: string) => setLines((cur) => cur.map((l) => (l.key === key ? { ...l, staffId } : l)));
  const toggleMethod = (m: PayMethod) => setMethods((cur) => (cur.includes(m) ? cur.filter((x) => x !== m) : [...cur, m]));

  const submit = () => {
    setProblem(null);
    if (lines.length === 0) return setProblem("Add a service or a product.");
    const unassigned = lines.find((l) => l.kind === "service" && !l.staffId);
    if (unassigned) return setProblem(`Choose who did ${unassigned.name}.`);
    if (methods.length === 0) return setProblem("Choose how the customer paid.");
    if (methods.length > 1) {
      const sum = methods.reduce((t, m) => t + Number(amounts[m] || 0), 0);
      if (Math.abs(sum - total) > 0.001) return setProblem(`The payments add up to ${naira(sum)} but the total is ${naira(total)}.`);
    }
    save.mutate();
  };

  if (receipt) {
    return (
      <WebFrame>
        <View style={[styles.centre, { paddingHorizontal: 24, gap: 16 }]}>
          <View style={styles.tick}>
            <Feather name="check" size={36} color={colors.white} />
          </View>
          <Text style={styles.doneTitle}>Sale recorded</Text>
          <Text style={styles.doneAmount}>{naira(receipt)}</Text>
          <Button
            title="Another sale"
            icon="plus"
            onPress={() => {
              setReceipt(null);
              setLines([]);
              setCustomer("");
              setMethods([]);
              setAmounts({});
              setReference("");
            }}
          />
          <Button title="Back to front desk" variant="secondary" onPress={() => router.back()} />
        </View>
      </WebFrame>
    );
  }

  const loading = staff.isPending || services.isPending || catalog.isPending;
  const failed = staff.isError || services.isError;

  return (
    <WebFrame>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior="padding">
        <ScreenHeader title="New sale" />
        <ScrollView contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 16 }} keyboardShouldPersistTaps="handled">
          {loading ? (
            <ActivityIndicator color={colors.leaf} style={{ marginTop: 30 }} />
          ) : failed ? (
            <View style={{ gap: 12 }}>
              <EmptyState icon="alert-circle" title="Couldn't load the price list" body={errorMessage(staff.error ?? services.error)} />
              <Button title="Try again" variant="secondary" onPress={() => { staff.refetch(); services.refetch(); catalog.refetch(); }} />
            </View>
          ) : (
            <>
              {(services.data ?? []).length > 0 ? (
                <View style={{ gap: 10 }}>
                  <Text style={salonStyles.section}>Services</Text>
                  <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                    {(services.data ?? []).map((s) => (
                      <Chip key={s.id} label={`${s.name} ${naira(s.price)}`} onPress={() => addService(s.id, s.name, s.price)} />
                    ))}
                  </View>
                </View>
              ) : null}

              <View style={{ gap: 10 }}>
                <Text style={salonStyles.section}>Products</Text>
                <ProductPicker items={catalog.data ?? []} inCart={inCart} onAdd={addProduct} />
              </View>

              {lines.length > 0 ? (
                <View style={{ gap: 10 }}>
                  <Text style={salonStyles.section}>This sale</Text>
                  {lines.map((l) => (
                    <View key={l.key} style={[salonStyles.card, { gap: 10 }]}>
                      <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
                        <View style={{ flex: 1, gap: 2 }}>
                          <Text style={salonStyles.itemTitle}>{l.name}</Text>
                          <Text style={salonStyles.itemMeta}>{naira(l.price)} each</Text>
                        </View>
                        <Pressable accessibilityRole="button" accessibilityLabel={`Fewer ${l.name}`} onPress={() => change(l.key, -1)} hitSlop={8}>
                          <Feather name="minus-circle" size={26} color={colors.leaf} />
                        </Pressable>
                        <Text style={styles.qty}>{l.qty}</Text>
                        <Pressable accessibilityRole="button" accessibilityLabel={`More ${l.name}`} onPress={() => change(l.key, 1)} hitSlop={8}>
                          <Feather name="plus-circle" size={26} color={colors.leaf} />
                        </Pressable>
                      </View>
                      <Text style={salonStyles.itemMeta}>{l.kind === "service" ? "Who did it?" : "Sold by (optional)"}</Text>
                      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                        {(staff.data ?? []).map((s) => (
                          <Chip key={s.id} label={s.name} selected={l.staffId === s.id} onPress={() => setStaff(l.key, s.id)} />
                        ))}
                      </View>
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
                  {allowedMethods.map((m) => (
                    <Chip key={m} label={methodLabel[m]} selected={methods.includes(m)} onPress={() => toggleMethod(m)} />
                  ))}
                </View>
                <Text style={salonStyles.hint}>Choose more than one if the customer pays in parts.</Text>
                {methods.length > 1
                  ? methods.map((m) => (
                      <TextField
                        key={m}
                        label={`${methodLabel[m]} amount (₦)`}
                        value={amounts[m] ?? ""}
                        onChangeText={(t) => setAmounts((a) => ({ ...a, [m]: t.replace(/[^\d.]/g, "") }))}
                        keyboardType="decimal-pad"
                      />
                    ))
                  : null}
                {methods.some((m) => m !== "cash") ? <TextField label="Transfer or POS reference (optional)" value={reference} onChangeText={setReference} /> : null}
              </View>

              {problem ? <Banner tone="danger" icon="alert-circle">{problem}</Banner> : null}

              <Button title={`Save sale · ${naira(total)}`} icon="check" loading={save.isPending} onPress={submit} />
            </>
          )}
        </ScrollView>
      </KeyboardAvoidingView>
    </WebFrame>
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
