import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { CreateVaultRequest, Vault, VaultStatusResponse } from "../api/types";
import CreateVaultDialog from "../components/CreateVaultDialog";
import VaultDetailPanel from "../components/VaultDetailPanel";
import { useToast } from "../components/Toast";

export default function VaultsPage() {
  const { toast } = useToast();
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [statuses, setStatuses] = useState<Record<string, VaultStatusResponse>>({});
  const [showCreate, setShowCreate] = useState(false);
  const [selectedVault, setSelectedVault] = useState<Vault | null>(null);

  const loadVaults = useCallback(() => {
    api.listVaults().then(setVaults).catch(() => {});
  }, []);

  useEffect(() => {
    loadVaults();
  }, [loadVaults]);

  useEffect(() => {
    if (vaults.length === 0) return;
    const loadStatuses = () => {
      vaults.forEach((v) => {
        api.getVaultStatus(v.id).then((s) => {
          setStatuses((prev) => ({ ...prev, [v.id]: s }));
        }).catch(() => {});
      });
    };
    loadStatuses();
    const interval = setInterval(loadStatuses, 5000);
    return () => clearInterval(interval);
  }, [vaults]);

  const handleCreate = async (data: CreateVaultRequest) => {
    await api.createVault(data);
    toast("Vault created", "success");
    loadVaults();
  };

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">Vaults</h1>
          <p className="text-sm text-text-secondary mt-1">Manage your knowledge sources</p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="bg-accent text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-accent-hover transition-colors"
        >
          Register New Vault
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {vaults.map((vault) => {
          const vs = statuses[vault.id];
          return (
            <div
              key={vault.id}
              onClick={() => setSelectedVault(vault)}
              className="bg-surface-secondary border border-border-primary rounded-xl p-5 hover:border-border-secondary transition-all cursor-pointer"
            >
              <div className="flex items-start justify-between">
                <div className="min-w-0 flex-1">
                  <h3 className="font-semibold text-text-primary">{vault.name}</h3>
                  <p className="text-sm text-text-muted mt-0.5 truncate">
                    {vault.description || "No description"}
                  </p>
                </div>
                <span
                  className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium shrink-0 ml-2 ${
                    vault.enabled
                      ? "bg-success-muted text-success"
                      : "bg-danger-muted text-danger"
                  }`}
                >
                  {vault.enabled ? "Active" : "Disabled"}
                </span>
              </div>
              <div className="mt-3 space-y-1 text-xs text-text-muted">
                <p className="capitalize">Type: {vault.source_type}</p>
                <p>Extensions: {vault.file_extensions.join(", ")}</p>
                {vault.repo_url && <p className="truncate">Repo: {vault.repo_url}</p>}
              </div>
              {vs?.last_job && (
                <div className="mt-3 pt-3 border-t border-border-primary">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-text-muted">Last index:</span>
                    <span className={`inline-flex items-center rounded-full px-2 py-0.5 font-medium ${
                      {
                        completed: "bg-success-muted text-success",
                        running: "bg-info-muted text-info",
                        pending: "bg-warning-muted text-warning",
                        failed: "bg-danger-muted text-danger",
                      }[vs.last_job.status] || ""
                    }`}>
                      {vs.last_job.status}
                    </span>
                  </div>
                  <p className="text-xs text-text-muted mt-1">
                    {vs.last_job.documents_processed} docs processed
                  </p>
                </div>
              )}
            </div>
          );
        })}

        {vaults.length === 0 && (
          <div className="col-span-full text-center py-12 text-text-muted">
            <p className="text-lg">No vaults registered</p>
            <p className="text-sm mt-1">Click "Register New Vault" to get started</p>
          </div>
        )}
      </div>

      <CreateVaultDialog
        open={showCreate}
        onClose={() => setShowCreate(false)}
        onCreate={handleCreate}
      />

      {selectedVault && (
        <VaultDetailPanel
          vault={selectedVault}
          onClose={() => setSelectedVault(null)}
          onUpdated={() => {
            loadVaults();
            setSelectedVault(null);
          }}
          onDeleted={() => {
            loadVaults();
            setSelectedVault(null);
          }}
        />
      )}
    </div>
  );
}
