/** Alice's and Bob's Monarch exports of October 2026, invented. */

const HEADER =
  "Date,Merchant,Category,Account,Original Statement,Notes,Amount,Tags";

export function csv(rows: string[]): Buffer {
  return Buffer.from(`${[HEADER, ...rows].join("\n")}\n`);
}

// Bob owes Alice 184.10 once she shares the hardware bill and takes 40% of
// the power bill; Alice owes Bob 36.00. The transfer pays the 148.10 between.
export const ALICE_OCTOBER = csv([
  "2026-10-02,Corner Grocer,Groceries,Alice Card,CORNER GROCER,,-84.20,shared",
  "2026-10-05,Lantern Cafe,Restaurants & Bars,Alice Card,LANTERN CAFE,,-46.00,shared",
  "2026-10-08,City Power,Gas & Electric,Alice Card,CITY POWER,,-120.00,shared",
  "2026-10-11,Bookshop,Shopping,Alice Card,BOOKSHOP,,-22.50,",
  "2026-10-14,Hardware Barn,Home Improvement,Alice Card,HARDWARE BARN,,-64.00,",
  "2026-10-18,Movie House,Entertainment & Recreation,Alice Card,MOVIE HOUSE,,-30.00,shared",
  "2026-10-25,Venmo,Transfer,Alice Checking,VENMO FROM BOB,,148.10,",
]);
export const BOB_OCTOBER = csv([
  "2026-10-03,Market Hall,Groceries,Bob Card,MARKET HALL,,-60.00,shared",
  "2026-10-06,Pharmacy,Shopping,Bob Card,PHARMACY,,-18.00,",
  "2026-10-12,Bakery,Groceries,Bob Card,BAKERY,,-12.00,shared",
  "2026-10-15,Climbing Gym,Entertainment & Recreation,Bob Card,CLIMBING GYM,,-40.00,",
  "2026-10-20,Garage,Shopping,Bob Card,GARAGE,,-9.00,",
  "2026-10-25,Venmo,Transfer,Bob Checking,VENMO TO ALICE,,-148.10,",
]);
