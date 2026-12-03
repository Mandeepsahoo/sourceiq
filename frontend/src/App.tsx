import { Navigate, Route, Routes, useParams } from "react-router-dom";
import { AppShell } from "@/components/app-shell";
import { EventsPage } from "@/pages/events-page";
import { RfxCopilotPage } from "@/pages/rfx-copilot-page";
import { RfxDistributionPage } from "@/pages/rfx-distribution-page";
import { SupplierInboxPage, SupplierMessagePage, SupplierUploadPage } from "@/pages/supplier-inbox-page";
import { WorkflowEntryPage } from "@/pages/workflow-entry-page";

function SavedRfxPage() {
  const { eventId } = useParams();
  return <RfxCopilotPage key={eventId} eventId={eventId} />;
}

function DistributionRoute() {
  const { eventId } = useParams();
  return <RfxDistributionPage key={eventId} />;
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<EventsPage />} />
        <Route path="events/new" element={<RfxCopilotPage />} />
        <Route path="events/:eventId" element={<SavedRfxPage />} />
        <Route path="responses" element={<SupplierInboxPage />} />
        <Route path="workflow/:area" element={<WorkflowEntryPage />} />
        <Route path="events/:eventId/distribution" element={<DistributionRoute />} />
        <Route path="events/:eventId/distribution/upload" element={<SupplierUploadPage />} />
        <Route path="events/:eventId/distribution/messages/:messageId" element={<SupplierMessagePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
