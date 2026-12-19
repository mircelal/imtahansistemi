import { Link } from "react-router-dom";
import PageHeader from "../../components/ui/PageHeader";

/** Alət: Sual kitabçaları. */
export default function QuestionBookletsPage() {
  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Sual kitabçaları"
        action={
          <Link
            to="/exams/yarat"
            className="inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white"
          >
            Sessiya yarat
          </Link>
        }
      />
    </div>
  );
}
