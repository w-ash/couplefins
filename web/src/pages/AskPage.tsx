import { useEffect } from "react";
import { Navigate, useNavigate } from "react-router";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { useFeatures } from "@/hooks/useFeatures";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useChatStore } from "@/lib/chat";

export function AskPage() {
  const { chat } = useFeatures();
  const isMobile = useIsMobile();
  const navigate = useNavigate();

  // On desktop, open the panel and go back instead of showing this page
  useEffect(() => {
    if (chat && !isMobile) {
      useChatStore.getState().setPanelOpen(true);
      navigate("/", { replace: true });
    }
  }, [chat, isMobile, navigate]);

  if (!chat) return <Navigate to="/" replace />;
  if (!isMobile) return null;
  return <ChatPanel fullScreen />;
}
