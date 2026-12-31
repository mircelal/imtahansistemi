import { create } from "zustand";
import { useAuthStore } from "../store/authStore";
import { triggerPdfDownload } from "./pdfBlob";

/** Cavab kartını PDF kimi yalnız admin endirir; digərləri baxıb çap edir. */
export function canDownloadAnswerCard() {
  return useAuthStore.getState().user?.role === "admin";
}

export function useCanDownloadAnswerCard() {
  return useAuthStore((s) => s.user?.role === "admin");
}

export function answerCardPreviewSrc(url: string, canDownload: boolean) {
  return canDownload ? `${url}#view=FitH` : `${url}#toolbar=0&navpanes=0&view=FitH`;
}

type OpenCard = { title: string; url: string; file: string };

export const useAnswerCardPrintStore = create<{ card: OpenCard | null }>(() => ({ card: null }));

export function closeAnswerCardPrint() {
  const { card } = useAnswerCardPrintStore.getState();
  if (card) URL.revokeObjectURL(card.url);
  useAnswerCardPrintStore.setState({ card: null });
}

export function deliverAnswerCard(blob: Blob, file: string, title = "Cavab kartı") {
  if (canDownloadAnswerCard()) {
    triggerPdfDownload(blob, file);
    return;
  }
  closeAnswerCardPrint();
  const url = URL.createObjectURL(new Blob([blob], { type: "application/pdf" }));
  useAnswerCardPrintStore.setState({ card: { title, url, file } });
}
