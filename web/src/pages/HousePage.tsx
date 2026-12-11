import { Home, House } from "lucide-react";
import { Link } from "react-router";
import { useGetHouse } from "@/api/generated/house/house";
import { Banner } from "@/components/Banner";
import { ExampleDataNotice } from "@/components/house/ExampleDataNotice";
import { LoansSection } from "@/components/house/LoansSection";
import { ManualCreditsSection } from "@/components/house/ManualCreditsSection";
import { PutInSection } from "@/components/house/PutInSection";
import { RecentActivitySection } from "@/components/house/RecentActivitySection";
import { SetAsideSection } from "@/components/house/SetAsideSection";
import { SharesSection } from "@/components/house/SharesSection";
import { UpcomingSection } from "@/components/house/UpcomingSection";
import { Loaded, Page } from "@/components/Page";
import { usePersonMaps } from "@/lib/persons";

export function HousePage() {
  const query = useGetHouse({ query: { staleTime: 60_000 } });
  const { getPersonName, getPersonColor, getPersonIndex } = usePersonMaps(
    query.data?.persons,
  );

  return (
    <Page width="5xl" icon={<House className="size-6" />} title="House">
      <Loaded query={query} label="Loading the house...">
        {(data) => (
          <div className="space-y-6">
            {data.asset && (
              <p className="text-sm text-muted-foreground">{data.asset.name}</p>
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
            {data.example_sections.length > 0 && <ExampleDataNotice />}
            <PutInSection
              example={data.example_sections.includes("put_in")}
              putIn={data.put_in}
              owners={data.persons}
            />
            <ManualCreditsSection owners={data.persons} />
            <SharesSection
              example={data.example_sections.includes("shares")}
              shares={data.shares}
              owners={data.persons}
              getPersonColor={getPersonColor}
              getPersonIndex={getPersonIndex}
            />
            <LoansSection
              example={data.example_sections.includes("loans")}
              loans={data.loans}
              pastLoans={data.past_loans}
              owners={data.persons}
              getPersonColor={getPersonColor}
            />
            <UpcomingSection
              example={data.example_sections.includes("upcoming")}
              upcoming={data.upcoming}
              recentPaid={data.recent_paid}
              loans={data.loans}
              pastLoans={data.past_loans}
            />
            <SetAsideSection
              example={data.example_sections.includes("set_aside")}
              setAside={data.set_aside}
              owners={data.persons}
            />
            <RecentActivitySection
              example={data.example_sections.includes("recent_activity")}
              activity={data.recent_activity}
              owners={data.persons}
              getPersonName={getPersonName}
              getPersonColor={getPersonColor}
            />
          </div>
        )}
      </Loaded>
    </Page>
  );
}
