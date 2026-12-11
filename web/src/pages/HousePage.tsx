import { FlaskConical, Home, House } from "lucide-react";
import { Link } from "react-router";
import { useGetHouse } from "@/api/generated/house/house";
import { Banner } from "@/components/Banner";
import { LoansSection } from "@/components/house/LoansSection";
import { ManualCreditsSection } from "@/components/house/ManualCreditsSection";
import { PutInSection } from "@/components/house/PutInSection";
import { RecentActivitySection } from "@/components/house/RecentActivitySection";
import { SetAsideSection } from "@/components/house/SetAsideSection";
import { SharesSection } from "@/components/house/SharesSection";
import { UpcomingSection } from "@/components/house/UpcomingSection";
import { Loaded, Page } from "@/components/Page";

export function HousePage() {
  const query = useGetHouse({ query: { staleTime: 60_000 } });

  return (
    <Page width="5xl" icon={<House className="size-6" />} title="House">
      <Loaded query={query} label="Loading the house...">
        {(data) => {
          const example = (section: string) =>
            data.example_sections.includes(section);
          return (
            <div className="space-y-6">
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
                    <Link to="/settings#settings-house" className="underline">
                      Set up the home in Settings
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
                    Alice and Bob are illustrative owners; the real house ledger
                    replaces this section by section as it is built.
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
              <RecentActivitySection
                example={example("recent_activity")}
                activity={data.recent_activity}
                owners={data.persons}
              />
            </div>
          );
        }}
      </Loaded>
    </Page>
  );
}
