import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router, useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, Alert, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { salonService } from "../services/salon";
import { colors } from "../theme";

const pct = (t: string) => t.replace(/[^\d.]/g, "");

export default function StaffEdit() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();
  const { id } = useLocalSearchParams<{ id: string }>();

  const staff = useQuery({ queryKey: ["salon-staff"], queryFn: salonService.staff });
  const services = useQuery({ queryKey: ["salon-services"], queryFn: salonService.services });
  const rates = useQuery({ queryKey: ["salon-commissions", id], queryFn: () => salonService.commissions(id) });

  const login = useQuery({ queryKey: ["salon-login", id], queryFn: () => salonService.loginStatus(id) });
  const person = staff.data?.find((s) => s.id === id);

  const [name, setName] = useState("");
  const [role, setRole] = useState("");
  const [phone, setPhone] = useState("");
  const [productPct, setProductPct] = useState("0");
  const [defaultPct, setDefaultPct] = useState("0");
  const [perService, setPerService] = useState<Record<string, string>>({});
  const [problem, setProblem] = useState<string | null>(null);
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginProblem, setLoginProblem] = useState<string | null>(null);
  const [loginDone, setLoginDone] = useState(false);

  useEffect(() => {
    if (person) {
      setName(person.name);
      setRole(person.role);
      setPhone(person.phone);
      setProductPct(String(Number(person.product_commission_percent)));
    }
  }, [person?.id]);

  useEffect(() => {
    if (rates.data) {
      setDefaultPct(String(Number(rates.data.default_percent)));
      setPerService(Object.fromEntries(rates.data.services.map((r) => [r.service, String(Number(r.percent))])));
    }
  }, [rates.data]);

  const save = useMutation({
    mutationFn: async () => {
      await salonService.saveStaff(id, { name: name.trim(), role: role.trim(), phone: phone.trim(), product_commission_percent: String(Number(productPct) || 0) });
      await salonService.saveCommissions(id, {
        default_percent: String(Number(defaultPct) || 0),
        services: Object.entries(perService)
          .filter(([, v]) => v.trim() !== "")
          .map(([service, v]) => ({ service, percent: String(Number(v) || 0) })),
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["salon-staff"] });
      queryClient.invalidateQueries({ queryKey: ["salon-commissions", id] });
      router.back();
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  const giveLogin = useMutation({
    mutationFn: () => salonService.giveLogin(id, { email: loginEmail.trim() || login.data?.email || "", password: loginPassword }),
    onSuccess: () => {
      setLoginPassword("");
      setLoginProblem(null);
      setLoginDone(true);
      queryClient.invalidateQueries({ queryKey: ["salon-login", id] });
    },
    onError: (e) => setLoginProblem(errorMessage(e)),
  });

  const remove = useMutation({
    mutationFn: () => salonService.removeStaff(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["salon-staff"] });
      router.back();
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  if (staff.isPending || services.isPending || rates.isPending) {
    return (
      <View style={styles.centre}>
        <ActivityIndicator color={colors.leaf} />
      </View>
    );
  }
  if (staff.isError || services.isError || rates.isError) {
    return (
      <View style={[styles.centre, { paddingHorizontal: 20, gap: 14 }]}>
        <EmptyState icon="alert-circle" title="Couldn't open this person" body={errorMessage(staff.error ?? services.error ?? rates.error)} />
        <Button
          title="Try again"
          variant="secondary"
          onPress={() => {
            staff.refetch();
            services.refetch();
            rates.refetch();
          }}
        />
      </View>
    );
  }
  if (!person) {
    return (
      <View style={[styles.centre, { paddingHorizontal: 20 }]}>
        <EmptyState icon="user-x" title="Staff member not found" body="They may have been removed." />
      </View>
    );
  }

  const submit = () => {
    setProblem(null);
    if (!name.trim()) return setProblem("A name is needed.");
    const all = [defaultPct, productPct, ...Object.values(perService).filter((v) => v.trim() !== "")];
    if (all.some((v) => Number(v) < 0 || Number(v) > 100 || Number.isNaN(Number(v)))) {
      return setProblem("Commission must be between 0 and 100.");
    }
    save.mutate();
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScreenHeader title={person.name} />
      <ScrollView contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 16 }} keyboardShouldPersistTaps="handled">
        <TextField label="Name" value={name} onChangeText={setName} autoCapitalize="words" />
        <TextField label="Role (optional)" value={role} onChangeText={setRole} autoCapitalize="words" />
        <TextField label="Phone (optional)" value={phone} onChangeText={setPhone} keyboardType="phone-pad" />

        <View style={salonStyles.card}>
          <Text style={salonStyles.section}>Commission</Text>
          <Text style={salonStyles.hint}>
            A percentage of the service price. Example: 40 means ₦6,000 on a ₦15,000 job. Set one rate for everything, then change it for any service that is different.
          </Text>
          <TextField label="Usual rate for every service (%)" value={defaultPct} onChangeText={(t) => setDefaultPct(pct(t))} keyboardType="decimal-pad" />

          {services.data.length > 0 ? <Text style={salonStyles.itemTitle}>Different rate for a service</Text> : null}
          {services.data.map((s) => (
            <TextField
              key={s.id}
              label={`${s.name} (%)`}
              value={perService[s.id] ?? ""}
              placeholder={`Usual (${defaultPct || 0})`}
              onChangeText={(t) => setPerService((cur) => ({ ...cur, [s.id]: pct(t) }))}
              keyboardType="decimal-pad"
            />
          ))}

          <TextField label="On products they sell (%)" value={productPct} onChangeText={(t) => setProductPct(pct(t))} keyboardType="decimal-pad" />
          <Text style={salonStyles.hint}>Leave products at 0 if staff earn nothing on products.</Text>
        </View>

        <View style={salonStyles.card}>
          <Text style={salonStyles.section}>Their own login</Text>
          <Text style={salonStyles.hint}>
            With a login, {person.name} can open the Check-O app and see only their own sales, commission and what they are owed. They cannot see
            anyone else or the salon's takings.
          </Text>
          {login.data?.has_login ? (
            <Banner tone="info" icon="check-circle">
              Login: {login.data.email}. Enter a new password below to reset it.
            </Banner>
          ) : null}
          <TextField
            label="Their email"
            value={loginEmail}
            onChangeText={setLoginEmail}
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            placeholder={login.data?.email || "name@example.com"}
          />
          <TextField label="Password (at least 8 characters)" value={loginPassword} onChangeText={setLoginPassword} secure autoCapitalize="none" />
          {loginProblem ? (
            <Banner tone="danger" icon="alert-circle">
              {loginProblem}
            </Banner>
          ) : null}
          {loginDone ? (
            <Banner tone="info" icon="check-circle">
              Done. Tell {person.name} to sign in to the app with that email and password.
            </Banner>
          ) : null}
          <Button
            title={login.data?.has_login ? "Reset login" : "Give a login"}
            variant="secondary"
            icon="key"
            loading={giveLogin.isPending}
            onPress={() => {
              setLoginProblem(null);
              setLoginDone(false);
              if (!loginEmail.trim() && !login.data?.email) return setLoginProblem("Enter their email.");
              if (loginPassword.length < 8) return setLoginProblem("The password needs at least 8 characters.");
              giveLogin.mutate();
            }}
          />
        </View>

        <Text style={salonStyles.hint}>Changing a rate only affects new sales. Sales already recorded keep the rate they had.</Text>

        {problem ? (
          <Banner tone="danger" icon="alert-circle">
            {problem}
          </Banner>
        ) : null}

        <Button title="Save" icon="check" loading={save.isPending} onPress={submit} />
        <Button
          title="Remove from staff list"
          variant="danger"
          loading={remove.isPending}
          onPress={() =>
            Alert.alert("Remove " + person.name + "?", "They won't appear in the till any more. Their past sales stay on record.", [
              { text: "Keep", style: "cancel" },
              { text: "Remove", style: "destructive", onPress: () => remove.mutate() },
            ])
          }
        />
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  centre: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.sand },
});
