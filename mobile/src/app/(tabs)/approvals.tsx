import { useCallback, useEffect, useState } from "react";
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
import { decideApproval, listApprovals } from "../../../lib/api";

type Approval = {
  id: string;
  job_title?: string;
  company_name?: string;
  status: string;
  tailored_notes?: string;
  created_at?: string;
};

const STATUS_COLORS: Record<string, { bg: string; text: string }> = {
  pending: { bg: "#422006", text: "#fde047" },
  approved: { bg: "#14532d", text: "#86efac" },
  rejected: { bg: "#450a0a", text: "#fca5a5" },
};

export default function ApprovalsScreen() {
  const [items, setItems] = useState<Approval[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [actingId, setActingId] = useState<string | null>(null);

  const loadApprovals = useCallback(async () => {
    try {
      const data = await listApprovals();
      setItems(Array.isArray(data) ? data : []);
    } catch (err: any) {
      Alert.alert(
        "Error loading approvals",
        err?.message ?? "Could not fetch approval queue."
      );
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadApprovals();
  }, [loadApprovals]);

  const handleDecision = async (
    item: Approval,
    decision: "approved" | "rejected"
  ) => {
    setActingId(item.id);
    try {
      await decideApproval(item.id, decision, item.tailored_notes);
      setItems((prev) =>
        prev.map((row) =>
          row.id === item.id ? { ...row, status: decision } : row
        )
      );
    } catch (err: any) {
      Alert.alert(
        "Action Failed",
        err?.message ?? `Could not mark as ${decision}.`
      );
    } finally {
      setActingId(null);
    }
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
      <Text style={styles.heading}>Approval Queue</Text>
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
            tintColor="#60a5fa"
          />
        }
        ListEmptyComponent={
          <Text style={styles.empty}>
            No approvals in the queue right now.
          </Text>
        }
        renderItem={({ item }) => {
          const badge = STATUS_COLORS[item.status?.toLowerCase()] ?? {
            bg: "#1e293b",
            text: "#cbd5e1",
          };
          const isPending = item.status?.toLowerCase() === "pending";
          const isActing = actingId === item.id;

          return (
            <View style={styles.card}>
              <View style={styles.cardHeader}>
                <Text style={styles.title}>
                  {item.job_title ?? "Queued Application"}
                </Text>
                <View style={[styles.badge, { backgroundColor: badge.bg }]}>
                  <Text style={[styles.badgeText, { color: badge.text }]}>
                    {item.status}
                  </Text>
                </View>
              </View>

              {item.company_name ? (
                <Text style={styles.meta}>{item.company_name}</Text>
              ) : null}

              {item.tailored_notes ? (
                <Text style={styles.notes}>{item.tailored_notes}</Text>
              ) : null}

              {isPending ? (
                <View style={styles.actions}>
                  <TouchableOpacity
                    style={[styles.rejectBtn, isActing && styles.disabled]}
                    disabled={isActing}
                    onPress={() => handleDecision(item, "rejected")}
                  >
                    <Text style={styles.rejectText}>Reject</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[styles.approveBtn, isActing && styles.disabled]}
                    disabled={isActing}
                    onPress={() => handleDecision(item, "approved")}
                  >
                    <Text style={styles.approveText}>
                      {isActing ? "Saving..." : "Approve"}
                    </Text>
                  </TouchableOpacity>
                </View>
              ) : null}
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
  heading: {
    color: "#f8fafc",
    fontSize: 24,
    fontWeight: "700",
    marginBottom: 16,
  },
  card: {
    backgroundColor: "#0f172a",
    borderColor: "#1e293b",
    borderWidth: 1,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
  },
  cardHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    gap: 8,
    marginBottom: 4,
  },
  title: {
    color: "#f8fafc",
    fontSize: 17,
    fontWeight: "600",
    flex: 1,
  },
  badge: {
    borderRadius: 6,
    paddingHorizontal: 8,
    paddingVertical: 3,
  },
  badgeText: {
    fontSize: 12,
    fontWeight: "600",
  },
  meta: {
    color: "#94a3b8",
    fontSize: 14,
    marginBottom: 8,
  },
  notes: {
    color: "#cbd5e1",
    fontSize: 13,
    marginBottom: 12,
  },
  actions: {
    flexDirection: "row",
    gap: 10,
    marginTop: 4,
  },
  rejectBtn: {
    flex: 1,
    borderColor: "#7f1d1d",
    borderWidth: 1,
    borderRadius: 8,
    paddingVertical: 10,
    alignItems: "center",
  },
  rejectText: {
    color: "#fca5a5",
    fontSize: 14,
    fontWeight: "600",
  },
  approveBtn: {
    flex: 1,
    backgroundColor: "#15803d",
    borderRadius: 8,
    paddingVertical: 10,
    alignItems: "center",
  },
  approveText: {
    color: "#f8fafc",
    fontSize: 14,
    fontWeight: "600",
  },
  disabled: {
    opacity: 0.6,
  },
  empty: {
    color: "#94a3b8",
    textAlign: "center",
    marginTop: 40,
  },
});
