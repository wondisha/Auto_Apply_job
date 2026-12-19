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
import { decideApproval, getToken, listApprovals } from "../../../lib/api";

export default function ApprovalsScreen() {
  const router = useRouter();
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadApprovals = useCallback(async () => {
    const token = await getToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    try {
      const data = await listApprovals();
      setItems(data);
    } catch (err: any) {
      Alert.alert("Failed to load approvals", err?.message ?? "Unknown error");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [router]);

  useEffect(() => {
    loadApprovals();
  }, [loadApprovals]);

  const handleDecision = async (id: string, status: "approved" | "rejected") => {
    try {
      await decideApproval(id, status);
      setItems((prev) =>
        prev.map((row) => (row.id === id ? { ...row, status } : row))
      );
    } catch (err: any) {
      Alert.alert("Update failed", err?.message ?? "Unknown error");
    }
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
      <Text style={styles.headerTitle}>Approval Queue</Text>

      <FlatList
        data={items}
        keyExtractor={(item) => item.id}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => {
              setRefreshing(true);
              loadApprovals();
            }}
          />
        }
        ListEmptyComponent={
          <Text style={styles.empty}>No items waiting for approval.</Text>
        }
        renderItem={({ item }) => (
          <View style={styles.card}>
            <View style={styles.row}>
              <Text style={styles.title}>{item.job_title ?? "Job"}</Text>
              <Text style={styles.badge}>{item.status}</Text>
            </View>
            <Text style={styles.meta}>{item.company_name ?? "Company"}</Text>
            {item.tailored_notes ? (
              <Text style={styles.notes}>{item.tailored_notes}</Text>
            ) : null}

            <View style={styles.actions}>
              <Pressable
                style={[styles.btn, styles.approveBtn]}
                onPress={() => handleDecision(item.id, "approved")}
              >
                <Text style={styles.btnText}>Approve</Text>
              </Pressable>
              <Pressable
                style={[styles.btn, styles.rejectBtn]}
                onPress={() => handleDecision(item.id, "rejected")}
              >
                <Text style={styles.btnText}>Reject</Text>
              </Pressable>
            </View>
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
    color: "#fbbf24",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
    fontSize: 12,
    fontWeight: "600",
    overflow: "hidden",
  },
  meta: { fontSize: 13, color: "#94a3b8" },
  notes: { fontSize: 13, color: "#cbd5e1", marginTop: 2 },
  actions: { flexDirection: "row", gap: 10, marginTop: 8 },
  btn: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  approveBtn: { backgroundColor: "#16a34a" },
  rejectBtn: { backgroundColor: "#dc2626" },
  btnText: { color: "#fff", fontWeight: "600", fontSize: 13 },
  empty: { color: "#94a3b8", textAlign: "center", marginTop: 40 },
});
