import { useMutation, useQuery } from "@tanstack/react-query";
import { LoaderCircle, X } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, readableError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { Claim, RecordData } from "../types";
import { formatDate, money } from "./common";
import { loadResource } from "./resources";

/**
 * File a claim by choosing the policy, vehicle and accident from lists,
 * instead of typing record IDs.
 */
export function NewClaimModal({ onClose }: { onClose: () => void }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isAgent = user?.role === "AGENT" || user?.role === "ADMIN";
  const [customerId, setCustomerId] = useState(user?.role === "CUSTOMER" ? String(user.customer_id ?? "") : "");
  const [policyId, setPolicyId] = useState("");
  const [accidentId, setAccidentId] = useState("");
  const [error, setError] = useState("");

  const customers = useQuery({ queryKey: ["claim-form", "customers"], queryFn: () => loadResource("customers"), enabled: isAgent });
  const policies = useQuery({ queryKey: ["claim-form", "policies"], queryFn: () => loadResource("policies") });
  const vehicles = useQuery({ queryKey: ["claim-form", "vehicles"], queryFn: () => loadResource("vehicles") });
  const accidents = useQuery({ queryKey: ["claim-form", "accidents"], queryFn: () => loadResource("accidents") });

  const byId = (records: RecordData[] | undefined) =>
    new Map((records ?? []).map((record) => [String(record.id), record]));
  const vehicleMap = useMemo(() => byId(vehicles.data), [vehicles.data]);
  const policy = (policies.data ?? []).find((item) => String(item.id) === policyId);
  const customerPolicies = (policies.data ?? []).filter(
    (item) => !customerId || String(item.customer_id) === customerId,
  );
  const policyAccidents = (accidents.data ?? []).filter(
    (item) => policy && String(item.vehicle_id) === String(policy.vehicle_id)
      && String(item.customer_id) === String(policy.customer_id),
  );

  const create = useMutation({
    mutationFn: async (payload: Record<string, unknown>) => (await api.post<Claim>("/claims/", payload)).data,
    onSuccess: (claim) => navigate(`/claims/${claim.id}`),
    onError: (problem) => setError(readableError(problem)),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!policy) return;
    const form = new FormData(event.currentTarget);
    setError("");
    create.mutate({
      policy_id: Number(policyId),
      vehicle_id: Number(policy.vehicle_id),
      accident_id: Number(accidentId),
      claim_type: String(form.get("claim_type")),
      claimed_amount: String(form.get("claimed_amount")),
      priority: String(form.get("priority")),
      description: String(form.get("description") ?? "") || null,
    });
  }

  const loading = policies.isLoading || vehicles.isLoading || accidents.isLoading || customers.isLoading;
  const loadError = policies.error ?? vehicles.error ?? accidents.error ?? customers.error;
  const vehicle = policy ? vehicleMap.get(String(policy.vehicle_id)) : undefined;

  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="new-claim-title">
        <div className="modal-heading">
          <div><h2 id="new-claim-title">File a claim</h2></div>
          <button className="icon-button" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>
        <form className="data-form" onSubmit={submit}>
          {loadError && <div className="form-alert" role="alert">{readableError(loadError)}</div>}
          {isAgent && (
            <label className="form-field form-field-wide">
              <span>Customer <em>*</em></span>
              <select required value={customerId} disabled={customers.isLoading}
                onChange={(event) => { setCustomerId(event.target.value); setPolicyId(""); setAccidentId(""); }}>
                <option value="" disabled>Select a customer</option>
                {(customers.data ?? []).map((customer) => (
                  <option key={String(customer.id)} value={String(customer.id)}>
                    {String(customer.name)} — {String(customer.email)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="form-field form-field-wide">
            <span>Policy <em>*</em></span>
            <select required value={policyId} disabled={loading || (isAgent && !customerId)}
              onChange={(event) => { setPolicyId(event.target.value); setAccidentId(""); }}>
              <option value="" disabled>{isAgent && !customerId ? "Select a customer first" : "Select a policy"}</option>
              {customerPolicies.map((item) => {
                const car = vehicleMap.get(String(item.vehicle_id));
                return (
                  <option key={String(item.id)} value={String(item.id)} disabled={String(item.status).toLowerCase() !== "active"}>
                    {String(item.policy_number)} · {car ? `${String(car.registration_number)} ${String(car.make)} ${String(car.model)}` : `Vehicle #${String(item.vehicle_id)}`}
                    {String(item.status).toLowerCase() !== "active" ? ` (${String(item.status).toLowerCase()})` : ""}
                  </option>
                );
              })}
            </select>
          </label>
          {policy && (
            <p className="form-guidance">
              Covers {vehicle ? String(vehicle.registration_number) : "this vehicle"} from {formatDate(policy.start_date)} to {formatDate(policy.end_date)},
              up to {money(policy.coverage_limit)} with a {money(policy.deductible)} deductible.
            </p>
          )}
          <label className="form-field form-field-wide">
            <span>Accident <em>*</em></span>
            <select required value={accidentId} disabled={!policy} onChange={(event) => setAccidentId(event.target.value)}>
              <option value="" disabled>{policy ? "Select the accident" : "Select a policy first"}</option>
              {policyAccidents.map((item) => (
                <option key={String(item.id)} value={String(item.id)}>
                  {formatDate(item.accident_date)} · {String(item.accident_type)} · {String(item.location)}
                </option>
              ))}
            </select>
          </label>
          {policy && !accidents.isLoading && policyAccidents.length === 0 && (
            <div className="form-alert">Report the accident for this vehicle first, then file the claim.</div>
          )}
          <label className="form-field">
            <span>Claim type <em>*</em></span>
            <select name="claim_type" required defaultValue="COLLISION">
              {["COLLISION", "THEFT", "FIRE", "FLOOD", "VANDALISM", "OTHER"].map((value) => (
                <option key={value} value={value}>{value.charAt(0) + value.slice(1).toLowerCase()}</option>
              ))}
            </select>
          </label>
          <label className="form-field">
            <span>Claimed amount <em>*</em></span>
            <input name="claimed_amount" required inputMode="decimal" pattern="[0-9]+(\.[0-9]{1,2})?" placeholder="0.00" />
          </label>
          <label className="form-field">
            <span>Priority <em>*</em></span>
            <select name="priority" required defaultValue="MEDIUM">
              <option value="LOW">Low</option><option value="MEDIUM">Medium</option><option value="HIGH">High</option>
            </select>
          </label>
          <label className="form-field form-field-wide">
            <span>What happened?</span>
            <textarea name="description" rows={3} maxLength={2000} />
          </label>
          {error && <div className="form-alert" role="alert">{error}</div>}
          <div className="form-actions">
            <button className="button button-secondary" type="button" onClick={onClose}>Cancel</button>
            <button className="button button-primary" type="submit" disabled={create.isPending || !policy || !accidentId}>
              {create.isPending && <LoaderCircle size={16} className="spin" />} File claim
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
