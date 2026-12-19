import { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  Pressable,
  RefreshControl,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useRouter } from "expo-router";
import { clearToken, createApplication, getToken, listJobs } from "../../../lib/api";

export default function JobsScreen() {
  const router = useRouter();
  const [jobs, setJobs] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadJobs = useCallback(async () => {
    const token = await getToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    try {
      const data = await listJobs();
      setJobs(data);
    } catch (err: any) {
      Alert.alert("Failed to load jobs", err?.message ?? "Unknown error");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [router]);

  useEffect(() => {
    loadJobs();
  }, [loadJobs]);

  const handleSaveDraft = async (jobId: string, title: string) => {
    try {
      await createApplication(jobId, "draft", `Saved from mobile: ${title}`);
      Alert.alert("Saved", `"${title}" added to Applications as draft.`);
    } catch (err: any) {
      Alert.alert("Error", err?.message ?? "Could not save application");
    }
  };

  const handleSignOut = async () => {
    await clearToken();
    router.replace("/login");
  };

  if (loading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#2563eb" />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Jobs Feed</Text>
        <Pressable onPress={handleSignOut}>
          <Text style={styles.signOut}>Sign Out</Text>
        </Pressable>
      </View>

      <FlatList
        data={jobs}
        keyExtractor={(item) => item.id}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => {
              setRefreshing(true);
              loadJobs();
            }}
          />
        }
        ListEmptyComponent={
          <Text style={styles.empty}>No jobs found in catalog yet.</Text>
        }
        renderItem={({ item }) => (
          <View style={styles.card}>
            <Text style={styles.jobTitle}>{item.title}</Text>
            <Text style={styles.meta}>
              {item.company_name} · {item.location ?? "Remote"}
            </Text>
            <Pressable
              style={styles.saveBtn}
              onPress={() => handleSaveDraft(item.id, item.title)}
            >
              <Text style={styles.saveBtnText}>Save Draft Application</Text>
            </Pressable>
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#0f172a", padding: 16 },
  center: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    backgroundColor: "#0f172a",
  },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 12,
    marginTop: 8,
  },
  headerTitle: { fontSize: 22, fontWeight: "700", color: "#f8fafc" },
  signOut: { color: "#f87171", fontWeight: "600" },
  card: {
    backgroundColor: "#1e293b",
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    gap: 6,
  },
  jobTitle: { fontSize: 16, fontWeight: "600", color: "#f8fafc" },
  meta: { fontSize: 13, color: "#94a3b8" },
  saveBtn: {
    marginTop: 8,
    backgroundColor: "#2563eb",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  saveBtnText: { color: "#fff", fontWeight: "600", fontSize: 13 },
  empty: { color: "#94a3b8", textAlign: "center", marginTop: 40 },
});
