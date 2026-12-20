import { useCallback, useState } from "react";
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
import { useFocusEffect } from "expo-router";
import { apiRequest, listApplications } from "../../../lib/api";

type Application = {
  id: string;
  job_id: string;
  job_title?: string;
  company_name?: string;
  location?: string;
  status: string;
  notes?: string;
  updated_at?: string;
};

const STATUS_COLORS: Record<string, { bg: string; text: string }> = {
  draft: { bg: "#1e3a5f", text: "#93c5fd" },
  saved: { bg: "#1e3a5f", text: "#93c5fd" },
  submitted: { bg: "#14532d", text: "#86efac" },
  applied: { bg: "#14532d", text: "#86efac" },
  rejected: { bg: "#450a0a", text: "#fca5a5" },
};

export default function ApplicationsScreen() {
  const [apps, setApps] = useState<Application[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const loadApps = useCallback(async () => {
    try {
      const data = await listApplications();
      setApps(Array.isArray(data) ? data : []);
    } catch (err: any) {
      Alert.alert(
        "Error loading applications",
        err?.message ?? "Could not fetch applications."
      );
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadApps();
    }, [loadApps])
  );

  const handleDelete = (item: Application) => {
    Alert.alert(
      "Remove Application",
      `Delete your ${item.status} application for "${item.job_title ?? "this job"}"?`,
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Delete",
          style: "destructive",
          onPress: async () => {
            setDeletingId(item.id);
            try {
              await apiRequest(`/api/v1/applications/${item.id}`, {
                method: "DELETE",
              });
              setApps((prev) => prev.filter((a) => a.id !== item.id));
            } catch (err: any) {
              Alert.alert(
                "Delete Failed",
                err?.message ?? "Could not delete application."
              );
            } finally {
              setDeletingId(null);
            }
          },
        },
      ]
    );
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
      <Text style={styles.heading}>My Applications</Text>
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
            tintColor="#60a5fa"
          />
        }
        ListEmptyComponent={
          <Text style={styles.empty}>
            No applications saved yet. Save one from the Jobs tab!
          </Text>
        }
        renderItem={({ item }) => {
          const badge = STATUS_COLORS[item.status?.toLowerCase()] ?? {
            bg: "#1e293b",
            text: "#cbd5e1",
          };
          const isDeleting = deletingId === item.id;
          return (
            <View style={styles.card}>
              <View style={styles.cardHeader}>
                <Text style={styles.title}>
                  {item.job_title ?? "Untitled Role"}
                </Text>
                <View style={[styles.badge, { backgroundColor: badge.bg }]}>
                  <Text style={[styles.badgeText, { color: badge.text }]}>
                    {item.status}
                  </Text>
                </View>
              </View>

              <Text style={styles.meta}>
                {[item.company_name, item.location].filter(Boolean).join(" · ") ||
                  "Details unavailable"}
              </Text>

              {item.notes ? (
                <Text style={styles.notes}>{item.notes}</Text>
              ) : null}

              <TouchableOpacity
                style={[styles.deleteBtn, isDeleting && styles.disabled]}
                disabled={isDeleting}
                onPress={() => handleDelete(item)}
              >
                <Text style={styles.deleteText}>
                  {isDeleting ? "Removing..." : "Remove Draft"}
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
  deleteBtn: {
    borderColor: "#7f1d1d",
    borderWidth: 1,
    borderRadius: 8,
    paddingVertical: 8,
    alignItems: "center",
  },
  deleteText: {
    color: "#fca5a5",
    fontSize: 13,
    fontWeight: "600",
  },
  disabled: {
    opacity: 0.5,
  },
  empty: {
    color: "#94a3b8",
    textAlign: "center",
    marginTop: 40,
    lineHeight: 20,
  },
});

