import { Feather } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Pressable, RefreshControl, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Chip, ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { salonService, StockItem } from "../services/salon";
import { colors, fonts, naira } from "../theme";

type Mode = "restock" | "count" | "limits";

/** The shop's shelf: what is left, what is running low, restocking and stock counts. */
export default function ShopStock() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const params = useLocalSearchParams<{ low?: string }>();
  const [onlyLow, setOnlyLow] = useState(params.low === "1");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<string | null>(null);

  const list = useQuery({ queryKey: ["shop-stock", onlyLow], queryFn: () => salonService.stock({ low: onlyLow }) });
  const needle = q.trim().toLowerCase();
  const rows = (list.data ?? []).filter((i) => !needle || i.name.toLowerCase().includes(needle));

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior="padding">
      <ScreenHeader title="Stock" />
      <ScrollView
        contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 14 }}
        keyboardShouldPersistTaps="handled"
        refreshControl={<RefreshControl refreshing={list.isFetching && !list.isPending} onRefresh={() => list.refetch()} tintColor={colors.leaf} />}
      >
        <Text style={salonStyles.hint}>
          Sales at the till and online orders take items off this count. When something reaches its warning level you get a message.
        </Text>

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
        </View>

        <View style={{ flexDirection: "row", gap: 8 }}>
          <Chip label="All items" selected={!onlyLow} onPress={() => setOnlyLow(false)} />
          <Chip label="Running low" selected={onlyLow} onPress={() => setOnlyLow(true)} />
        </View>

        {list.isPending ? (
          <ActivityIndicator color={colors.leaf} style={{ marginTop: 30 }} />
        ) : list.isError ? (
          <View style={{ gap: 12 }}>
            <EmptyState icon="alert-circle" title="Couldn't load your stock" body={errorMessage(list.error)} />
            <Button title="Try again" variant="secondary" onPress={() => list.refetch()} />
          </View>
        ) : rows.length === 0 ? (
          <EmptyState
            icon="package"
            title={onlyLow ? "Nothing is running low" : "No products yet"}
            body={onlyLow ? "Items show here when they reach their warning level." : "Add products under the Products tab and they will appear here."}
          />
        ) : (
          rows.map((item) => <StockRow key={item.id} item={item} open={open === item.id} onToggle={() => setOpen(open === item.id ? null : item.id)} />)
        )}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

function StockRow({ item, open, onToggle }: { item: StockItem; open: boolean; onToggle: () => void }) {
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<Mode>("restock");
  const [qty, setQty] = useState("");
  const [note, setNote] = useState("");
  const [counted, setCounted] = useState("");
  const [reason, setReason] = useState("");
  const [level, setLevel] = useState(String(item.low_stock_threshold));
  const [cost, setCost] = useState(item.cost_price ? String(Number(item.cost_price)) : "");
  const [price, setPrice] = useState(String(Number(item.price)));
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const finish = (message: string) => {
    setProblem(null);
    setDone(message);
    setQty("");
    setNote("");
    setCounted("");
    setReason("");
    queryClient.invalidateQueries({ queryKey: ["shop-stock"] });
    queryClient.invalidateQueries({ queryKey: ["salon-summary"] });
  };
  const fail = (e: unknown) => {
    setDone(null);
    setProblem(errorMessage(e));
  };

  const doRestock = useMutation({
    mutationFn: () => salonService.restock(item.id, { quantity: Number(qty), note: note.trim() }),
    onSuccess: (r) => finish(`Done. ${r.name} now has ${r.stock}.`),
    onError: fail,
  });
  const doCount = useMutation({
    mutationFn: () => salonService.countStock(item.id, { counted: Number(counted), reason: reason.trim() }),
    onSuccess: (r) => finish(`Saved. ${r.name} now has ${r.stock}.`),
    onError: fail,
  });
  const doLimits = useMutation({
    mutationFn: () =>
      salonService.stockLimits(item.id, {
        low_stock_threshold: Number(level),
        ...(cost.trim() ? { cost_price: Number(cost).toFixed(2) } : {}),
        ...(price.trim() ? { price: Number(price).toFixed(2) } : {}),
      }),
    onSuccess: (r) => { setPrice(String(Number(r.price))); finish("Saved."); },
    onError: fail,
  });

  const out = item.stock <= 0;
  return (
    <View style={salonStyles.card}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${item.name}, ${item.stock} in stock`} onPress={onToggle} style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
        <View style={{ flex: 1, gap: 2 }}>
          <Text style={salonStyles.itemTitle}>{item.name}</Text>
          <Text style={salonStyles.itemMeta}>
            {naira(item.price)} · warns at {item.low_stock_threshold}
          </Text>
        </View>
        <View style={{ alignItems: "flex-end", gap: 2 }}>
          <Text style={[styles.count, item.is_low && { color: colors.red }]}>{item.stock}</Text>
          {item.is_low ? <Text style={[salonStyles.itemMeta, { color: colors.red }]}>{out ? "finished" : "running low"}</Text> : null}
        </View>
        <Feather name={open ? "chevron-up" : "chevron-down"} size={20} color={colors.muted} />
      </Pressable>

      {open ? (
        <View style={{ gap: 12 }}>
          <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
            <Chip label="Goods came in" selected={mode === "restock"} onPress={() => { setMode("restock"); setProblem(null); setDone(null); }} />
            <Chip label="Count the shelf" selected={mode === "count"} onPress={() => { setMode("count"); setProblem(null); setDone(null); }} />
            <Chip label="Settings" selected={mode === "limits"} onPress={() => { setMode("limits"); setProblem(null); setDone(null); }} />
          </View>

          {mode === "restock" ? (
            <>
              <TextField label="How many came in?" value={qty} onChangeText={(t) => setQty(t.replace(/\D/g, ""))} keyboardType="number-pad" />
              <TextField label="Note (optional)" value={note} onChangeText={setNote} placeholder="e.g. Delivery from supplier" />
              <Button
                title="Add to stock"
                icon="plus"
                loading={doRestock.isPending}
                onPress={() => {
                  setProblem(null);
                  if (!(Number(qty) >= 1)) return setProblem("Enter how many came in.");
                  doRestock.mutate();
                }}
              />
            </>
          ) : null}

          {mode === "count" ? (
            <>
              <Text style={salonStyles.hint}>The system says {item.stock}. Count what is really on the shelf and enter it.</Text>
              <TextField label="Number on the shelf" value={counted} onChangeText={(t) => setCounted(t.replace(/\D/g, ""))} keyboardType="number-pad" />
              <TextField label="Reason, if it is different" value={reason} onChangeText={setReason} placeholder="e.g. Two damaged" />
              <Button
                title="Save the count"
                icon="check"
                loading={doCount.isPending}
                onPress={() => {
                  setProblem(null);
                  if (counted.trim() === "") return setProblem("Enter the number you counted.");
                  doCount.mutate();
                }}
              />
            </>
          ) : null}

          {mode === "limits" ? (
            <>
              <TextField label="Selling price (₦)" value={price} onChangeText={(t) => setPrice(t.replace(/[^\d.]/g, ""))} keyboardType="decimal-pad" />
              <TextField label="Warn me when this many are left" value={level} onChangeText={(t) => setLevel(t.replace(/\D/g, ""))} keyboardType="number-pad" />
              <TextField label="What it costs you (₦, for profit)" value={cost} onChangeText={(t) => setCost(t.replace(/[^\d.]/g, ""))} keyboardType="decimal-pad" />
              <Text style={salonStyles.hint}>A new selling price applies to future sales and to the online shop. Sales already made keep the price they were sold at. Your cost price is used to work out profit, and staff never see it.</Text>
              <Button
                title="Save"
                icon="check"
                loading={doLimits.isPending}
                onPress={() => {
                  setProblem(null);
                  if (level.trim() === "") return setProblem("Enter the warning number.");
                  if (price.trim() === "" || Number(price) <= 0) return setProblem("Enter the selling price.");
                  doLimits.mutate();
                }}
              />
            </>
          ) : null}

          {problem ? <Banner tone="danger" icon="alert-circle">{problem}</Banner> : null}
          {done ? <Banner tone="info" icon="check-circle">{done}</Banner> : null}
        </View>
      ) : null}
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
  count: { fontFamily: fonts.display, fontSize: 24, color: colors.ink },
});
