import { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  RefreshControl,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useRouter } from "expo-router";
import { getToken, listApplications } from "../../../lib/api";

export default function ApplicationsScreen() {
  const router = useRouter();
  const [apps, setApps] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadApps = useCallback(async () => {
    const token = await getToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    try {
      const data = await listApplications();
      setApps(data);
    } catch (err: any) {
      Alert.alert("Failed to load applications", err?.message ?? "Unknown error");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [router]);

  useEffect(() => {
    loadApps();
  }, [loadApps]);

  if (loading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#2563eb" />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <Text style={styles.headerTitle}>My Applications</Text>

      <FlatList
        data={apps}
        keyExtractor={(item) => item.id}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => {
              setRefreshing(true);
              loadApps();
            }}
          />
        }
        ListEmptyComponent={
          <Text style={styles.empty}>No applications yet. Save one from Jobs.</Text>
        }
        renderItem={({ item }) => (
          <View style={styles.card}>
            <View style={styles.row}>
              <Text style={styles.title}>{item.job_title ?? "Untitled Role"}</Text>
              <Text style={styles.badge}>{item.status}</Text>
            </View>
            <Text style={styles.meta}>
              {item.company_name ?? "Unknown"} · {item.location ?? "Remote"}
            </Text>
            {item.notes ? <Text style={styles.notes}>{item.notes}</Text> : null}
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
  headerTitle: {
    fontSize: 22,
    fontWeight: "700",
    color: "#f8fafc",
    marginBottom: 12,
    marginTop: 8,
  },
  card: {
    backgroundColor: "#1e293b",
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    gap: 6,
  },
  row: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: 8,
  },
  title: { fontSize: 16, fontWeight: "600", color: "#f8fafc", flex: 1 },
  badge: {
    backgroundColor: "#334155",
    color: "#38bdf8",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
    fontSize: 12,
    fontWeight: "600",
    overflow: "hidden",
  },
  meta: { fontSize: 13, color: "#94a3b8" },
  notes: { fontSize: 13, color: "#cbd5e1", marginTop: 2 },
  empty: { color: "#94a3b8", textAlign: "center", marginTop: 40 },
});
