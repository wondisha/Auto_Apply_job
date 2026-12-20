import { useEffect, useState, useCallback } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  Platform,
  RefreshControl,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { router } from "expo-router";
import { clearToken, createApplication, listJobs } from "../../../lib/api";

type Job = {
  id: string;
  title: string;
  company_name?: string;
  location?: string;
  url?: string;
};

export default function JobsScreen() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [savingId, setSavingId] = useState<string | null>(null);

  const loadJobs = useCallback(async () => {
    try {
      const data = await listJobs();
      setJobs(Array.isArray(data) ? data : []);
    } catch (err: any) {
      Alert.alert("Error loading jobs", err?.message ?? "Could not fetch jobs.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadJobs();
  }, [loadJobs]);

  const handleSaveDraft = async (job: Job) => {
    setSavingId(job.id);
    try {
      await createApplication(job.id, "draft", `Saved from mobile: ${job.title}`);
      Alert.alert(
        "Draft Saved",
        `"${job.title}" has been added to your Applications tab.`,
        [
          { text: "Keep Browsing", style: "cancel" },
          { text: "View Applications", onPress: () => router.push("/applications") },
        ]
      );
    } catch (err: any) {
      const msg = String(err?.message ?? "");
      const isConflict =
        err?.status === 409 ||
        msg.includes("409") ||
        msg.toLowerCase().includes("already saved");

      if (isConflict) {
        Alert.alert(
          "Already Saved",
          `"${job.title}" is already in your Applications list.`,
          [
            { text: "OK", style: "cancel" },
            { text: "View Applications", onPress: () => router.push("/applications") },
          ]
        );
      } else {
        Alert.alert("Error", msg || "Could not save draft application.");
      }
    } finally {
      setSavingId(null);
    }
  };

  const handleSignOut = async () => {
    await clearToken();
    router.replace("/login");
  };

  if (loading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#60a5fa" />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.heading}>Jobs Feed</Text>
        <TouchableOpacity onPress={handleSignOut}>
          <Text style={styles.signOut}>Sign Out</Text>
        </TouchableOpacity>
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
            tintColor="#60a5fa"
          />
        }
        ListEmptyComponent={
          <Text style={styles.empty}>No jobs found yet.</Text>
        }
        renderItem={({ item }) => {
          const isSaving = savingId === item.id;
          return (
            <View style={styles.card}>
              <Text style={styles.title}>{item.title}</Text>
              <Text style={styles.meta}>
                {[item.company_name, item.location].filter(Boolean).join(" · ") ||
                  "Details unavailable"}
              </Text>
              <TouchableOpacity
                style={[styles.button, isSaving && styles.buttonDisabled]}
                disabled={isSaving}
                onPress={() => handleSaveDraft(item)}
              >
                <Text style={styles.buttonText}>
                  {isSaving ? "Saving..." : "Save Draft Application"}
                </Text>
              </TouchableOpacity>
            </View>
          );
        }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#020617",
    paddingHorizontal: 16,
    paddingTop: Platform.OS === "ios" ? 12 : 16,
  },
  center: {
    flex: 1,
    backgroundColor: "#020617",
    alignItems: "center",
    justifyContent: "center",
  },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 16,
  },
  heading: {
    color: "#f8fafc",
    fontSize: 24,
    fontWeight: "700",
  },
  signOut: {
    color: "#f87171",
    fontSize: 15,
    fontWeight: "600",
  },
  card: {
    backgroundColor: "#0f172a",
    borderColor: "#1e293b",
    borderWidth: 1,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
  },
  title: {
    color: "#f8fafc",
    fontSize: 17,
    fontWeight: "600",
    marginBottom: 4,
  },
  meta: {
    color: "#94a3b8",
    fontSize: 14,
    marginBottom: 14,
  },
  button: {
    backgroundColor: "#1d4ed8",
    borderRadius: 8,
    paddingVertical: 12,
    alignItems: "center",
  },
  buttonDisabled: {
    opacity: 0.6,
  },
  buttonText: {
    color: "#f8fafc",
    fontSize: 15,
    fontWeight: "600",
  },
  empty: {
    color: "#94a3b8",
    textAlign: "center",
    marginTop: 40,
  },
});
