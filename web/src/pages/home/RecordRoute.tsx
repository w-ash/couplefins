import { useParams } from "react-router";
import { RecordNotFound } from "@/components/home/record/RecordMissing";
import { RecordPage } from "@/components/home/record/RecordPage";
import { linkOfPath } from "@/components/home/record/record";
import { HOME_ROOT } from "@/lib/navigation";

/** The page of the record a Home path names; Not found for a path that names none. */
export function RecordRoute() {
  const { page, id } = useParams();
  const link = linkOfPath(`${HOME_ROOT}/${page}/${id}`);
  if (!link) return <RecordNotFound />;
  return <RecordPage key={link.id} link={link} />;
}
