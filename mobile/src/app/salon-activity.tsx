import { useQuery } from "@tanstack/react-query";
import { ActivityIndicator, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader, salonStyles } from "../components/salonUi";
import { Button, EmptyState } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { salonService } from "../services/salon";
import { colors } from "../theme";

export default function SalonActivity() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const log = useQuery({ queryKey: ["salon-activity"], queryFn: salonService.activity });

  return (
    <View style={{ flex: 1, backgroundColor: colors.sand }}>
      <ScreenHeader title="Activity" />
      {log.isPending ? (
        <View style={styles.centre}>
          <ActivityIndicator color={colors.leaf} />
        </View>
      ) : log.isError ? (
        <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
          <EmptyState icon="alert-circle" title="Couldn't load the activity" body={errorMessage(log.error)} />
          <Button title="Try again" variant="secondary" onPress={() => log.refetch()} />
        </View>
      ) : (
        <ScrollView
          contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 10 }}
          refreshControl={<RefreshControl refreshing={log.isFetching} onRefresh={() => log.refetch()} tintColor={colors.leaf} />}
        >
          <Text style={salonStyles.hint}>Every void, payment, rate change and close is recorded here with who did it. It cannot be edited.</Text>
          {log.data.length === 0 ? (
            <EmptyState icon="activity" title="Nothing yet" body="Changes will show up here." />
          ) : (
            log.data.map((a) => (
              <View key={a.id} style={salonStyles.card}>
                <Text style={salonStyles.itemTitle}>{a.detail || a.action}</Text>
                <Text style={salonStyles.itemMeta}>
                  {new Date(a.created_at).toLocaleString("en-NG", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
                  {a.who ? ` · ${a.who}` : ""}
                </Text>
              </View>
            ))
          )}
        </ScrollView>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center" },
});
