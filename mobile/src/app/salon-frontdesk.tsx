import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, RefreshControl, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader, salonStyles } from "../components/salonUi";
import { Banner, Button, EmptyState, TextField } from "../components/ui";
import { errorMessage } from "../config/api";
import { useStatusBar } from "../hooks/useStatusBar";
import { FrontDeskPerson, salonService } from "../services/salon";
import { colors } from "../theme";

/** The owner gives a receptionist her own login. She can sell and nothing else. */
export default function SalonFrontDesk() {
  useStatusBar("dark");
  const insets = useSafeAreaInsets();
  const queryClient = useQueryClient();
  const people = useQuery({ queryKey: ["salon-frontdesk"], queryFn: salonService.frontDesk });
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  const add = useMutation({
    mutationFn: () => salonService.addFrontDesk({ name: name.trim(), email: email.trim(), password }),
    onSuccess: () => {
      setName("");
      setEmail("");
      setPassword("");
      setProblem(null);
      queryClient.invalidateQueries({ queryKey: ["salon-frontdesk"] });
    },
    onError: (e) => setProblem(errorMessage(e)),
  });

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.sand }} behavior="padding">
      <ScreenHeader title="Front desk" />
      <ScrollView
        contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: insets.bottom + 40, gap: 14 }}
        keyboardShouldPersistTaps="handled"
        refreshControl={<RefreshControl refreshing={people.isFetching && !people.isPending} onRefresh={() => people.refetch()} tintColor={colors.leaf} />}
      >
        <Banner tone="info" icon="info">
          A receptionist can ring up sales and choose who did the work. She cannot see commission or takings, change a price, or edit or cancel a sale. Only you can.
        </Banner>

        {people.isPending ? (
          <ActivityIndicator color={colors.leaf} />
        ) : people.isError ? (
          <View style={{ gap: 12 }}>
            <EmptyState icon="alert-circle" title="Couldn't load the list" body={errorMessage(people.error)} />
            <Button title="Try again" variant="secondary" onPress={() => people.refetch()} />
          </View>
        ) : people.data.length === 0 ? (
          <EmptyState icon="user" title="No receptionist yet" body="Add one below. She signs in with the email and password you set." />
        ) : (
          people.data.map((p) => <Person key={p.id} person={p} />)
        )}

        <View style={[salonStyles.card, { gap: 12 }]}>
          <Text style={salonStyles.section}>Add a receptionist</Text>
          <TextField label="Name" value={name} onChangeText={setName} autoCapitalize="words" />
          <TextField label="Email she will sign in with" value={email} onChangeText={setEmail} keyboardType="email-address" autoCapitalize="none" />
          <TextField label="Password (at least 8 characters)" value={password} onChangeText={setPassword} secureTextEntry autoCapitalize="none" />
          {problem ? <Banner tone="danger" icon="alert-circle">{problem}</Banner> : null}
          <Button
            title="Create login"
            icon="user-plus"
            loading={add.isPending}
            onPress={() => {
              setProblem(null);
              if (!name.trim()) return setProblem("Enter her name.");
              if (!email.includes("@")) return setProblem("Enter a valid email.");
              if (password.length < 8) return setProblem("The password needs at least 8 characters.");
              add.mutate();
            }}
          />
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

function Person({ person }: { person: FrontDeskPerson }) {
  const queryClient = useQueryClient();
  const [resetting, setResetting] = useState(false);
  const [password, setPassword] = useState("");
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const reset = useMutation({
    mutationFn: () => salonService.resetFrontDesk(person.id, { email: person.email, password }),
    onSuccess: () => {
      setPassword("");
      setResetting(false);
      setProblem(null);
      setDone("New password saved.");
    },
    onError: (e) => setProblem(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: () => salonService.removeFrontDesk(person.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["salon-frontdesk"] }),
    onError: (e) => setProblem(errorMessage(e)),
  });

  return (
    <View style={[salonStyles.card, { gap: 10 }]}>
      <Text style={salonStyles.itemTitle}>{person.name}</Text>
      <Text style={salonStyles.itemMeta}>{person.email}</Text>

      {resetting ? (
        <>
          <TextField label="New password" value={password} onChangeText={setPassword} secureTextEntry autoCapitalize="none" />
          <View style={{ flexDirection: "row", gap: 10 }}>
            <View style={{ flex: 1 }}>
              <Button title="Save" loading={reset.isPending} onPress={() => (password.length < 8 ? setProblem("At least 8 characters.") : reset.mutate())} />
            </View>
            <View style={{ flex: 1 }}>
              <Button title="Cancel" variant="secondary" onPress={() => { setResetting(false); setProblem(null); }} />
            </View>
          </View>
        </>
      ) : (
        <View style={{ flexDirection: "row", gap: 10 }}>
          <View style={{ flex: 1 }}>
            <Button title="New password" variant="secondary" icon="key" onPress={() => { setResetting(true); setDone(null); }} />
          </View>
          <View style={{ flex: 1 }}>
            <Button
              title={confirmRemove ? "Tap again to remove" : "Remove"}
              variant="secondary"
              icon="trash-2"
              loading={remove.isPending}
              onPress={() => (confirmRemove ? remove.mutate() : setConfirmRemove(true))}
            />
          </View>
        </View>
      )}
      {problem ? <Banner tone="danger" icon="alert-circle">{problem}</Banner> : null}
      {done ? <Banner tone="info" icon="check-circle">{done}</Banner> : null}
    </View>
  );
}
