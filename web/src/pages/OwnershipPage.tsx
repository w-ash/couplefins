import { FlaskConical, Home, House } from "lucide-react";
import { Link } from "react-router";
import { useGetHouse } from "@/api/generated/house/house";
import { Banner } from "@/components/Banner";
import { CoOwnedAssetEditor } from "@/components/CoOwnedAssetEditor";
import { AdvancesSection } from "@/components/house/AdvancesSection";
import { LoansSection } from "@/components/house/LoansSection";
import { ManualCreditsSection } from "@/components/house/ManualCreditsSection";
import {
  PlanByAreaSection,
  usePlanByArea,
} from "@/components/house/PlanByAreaSection";
import { PutInSection } from "@/components/house/PutInSection";
import { RecentActivitySection } from "@/components/house/RecentActivitySection";
import { SetAsideSection } from "@/components/house/SetAsideSection";
import { SharesSection } from "@/components/house/SharesSection";
import { UpcomingSection } from "@/components/house/UpcomingSection";
import { Loaded, Page } from "@/components/Page";
import { Section } from "@/components/Section";
import { scrollToId, useScrollToHash } from "@/hooks/useScrollToHash";

/** The co-owned home's ledger, the plan model's figures by area, and the home's setup. */
export function OwnershipPage() {
  const query = useGetHouse({ query: { staleTime: 60_000 } });
  const plan = usePlanByArea();
  // Both reads draw above House setup, so a link to #setup waits for both.
  useScrollToHash(!query.isLoading && !plan.isLoading);

  return (
    <Page width="5xl" icon={<House className="size-6" />} title="Ownership">
      <div className="space-y-6">
        <Loaded query={query} label="Loading the house...">
          {(data) => {
            const example = (section: string) =>
              data.example_sections.includes(section);
            return (
              <>
                {data.asset && (
                  <p className="text-sm text-muted-foreground">
                    {data.asset.name}
                  </p>
                )}
                {data.asset === null && (
                  <Banner
                    tone="warning"
                    role="status"
                    icon={Home}
                    title="No house set up yet"
                  >
                    <p>
                      The figures below are examples until the home is set up.{" "}
                      {/* The hook scrolls only when the hash changes, so a tap
                          with #setup already in the URL scrolls here. */}
                      <Link
                        to="#setup"
                        onClick={() => scrollToId("setup")}
                        className="underline"
                      >
                        Set up the home below
                      </Link>
                    </p>
                  </Banner>
                )}
                {data.example_sections.length > 0 && (
                  <Banner
                    tone="warning"
                    role="status"
                    icon={FlaskConical}
                    title="Example figures"
                  >
                    <p>
                      Alice and Bob are illustrative owners; the real house
                      ledger replaces this section by section as it is built.
                    </p>
                  </Banner>
                )}
                <PutInSection
                  example={example("put_in")}
                  putIn={data.put_in}
                  owners={data.persons}
                />
                <ManualCreditsSection owners={data.persons} />
                <SharesSection
                  example={example("shares")}
                  shares={data.shares}
                  owners={data.persons}
                />
                <LoansSection
                  example={example("loans")}
                  loans={data.loans}
                  pastLoans={data.past_loans}
                  owners={data.persons}
                />
                <UpcomingSection
                  example={example("upcoming")}
                  upcoming={data.upcoming}
                  recentPaid={data.recent_paid}
                  loans={data.loans}
                  pastLoans={data.past_loans}
                />
                <SetAsideSection
                  example={example("set_aside")}
                  setAside={data.set_aside}
                  owners={data.persons}
                />
                <AdvancesSection
                  example={example("advances")}
                  advances={data.advances}
                  owners={data.persons}
                />
                <RecentActivitySection
                  example={example("recent_activity")}
                  activity={data.recent_activity}
                  owners={data.persons}
                />
              </>
            );
          }}
        </Loaded>
        <PlanByAreaSection query={plan} />
        <Section
          id="setup"
          title="House setup"
          description="The co-owned home: which contributions count toward shares, the repair threshold, and the balance last read from the bank."
        >
          <CoOwnedAssetEditor />
        </Section>
      </div>
    </Page>
  );
}
