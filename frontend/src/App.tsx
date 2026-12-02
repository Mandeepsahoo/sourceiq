import { Navigate, Route, Routes, useParams } from "react-router-dom";
import { AppShell } from "@/components/app-shell";
import { EventsPage } from "@/pages/events-page";
import { RfxCopilotPage } from "@/pages/rfx-copilot-page";

function SavedRfxPage() {
  const { eventId } = useParams();
  return <RfxCopilotPage key={eventId} eventId={eventId} />;
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<EventsPage />} />
        <Route path="events/new" element={<RfxCopilotPage />} />
        <Route path="events/:eventId" element={<SavedRfxPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
