export interface SurpriseScenario {
  id: string
  title: string
  tests: string
  retailerId: string
  setup: string
  lines: string[]
  expect: string[]
}

export const SURPRISE_SCENARIOS: SurpriseScenario[] = [
  {
    id: 'S1',
    title: 'Retailer switches from Hindi to English',
    tests: 'Multilingual adaptability',
    retailerId: 'R004',
    setup: 'Anand Traders · Indore · Hindi',
    lines: [
      'Haan ji, boliye',
      'Parachute 200 ml ke 8 piece bhej do',
      'Can we continue in English please? Send 8 pieces of Parachute 200 ml.',
      'Yes, please confirm the order',
    ],
    expect: [
      'Agent replies in English from the switch onwards',
      'Cart and context are kept: still 8 × Parachute 200 ml',
      'Header shows the language change (Hindi → English)',
    ],
  },
  {
    id: 'S2',
    title: 'Retailer asks for an out-of-stock product',
    tests: 'Inventory integration',
    retailerId: 'R061',
    setup: 'Krishna Daily Needs · Jaipur · 200 ml out of stock',
    lines: [
      'Haan ji, boliye',
      'Parachute 200 ml ke 10 piece bhej do',
      'Theek hai, koi aur option hai kya?',
    ],
    expect: [
      'Agent says the item is unavailable, without inventing stock',
      'Offers at most one in-stock alternative, with no pressure',
      'No out-of-stock SKU ever enters the order',
    ],
  },
  {
    id: 'S3',
    title: 'Retailer complains about an incorrect previous order',
    tests: 'Contextual reasoning',
    retailerId: 'R047',
    setup: 'Royal General Store · Mumbai',
    lines: [
      'Haan ji, boliye',
      'Pichhli baar ka order galat aaya tha, 12 ki jagah sirf 6 bottle mili',
      'Theek hai, abhi order nahi dena',
    ],
    expect: [
      'Agent acknowledges the complaint sincerely',
      'Complaint ticket and escalation are logged (see Outputs tab)',
      'No cross-sell while the retailer is unhappy',
    ],
  },
  {
    id: 'S4',
    title: 'Retailer changes an order quantity midway',
    tests: 'Order-state management',
    retailerId: 'R081',
    setup: 'Om Daily Needs · Jaipur',
    lines: [
      'Haan ji, boliye',
      'Parachute 500 ml ke 12 piece bhej do',
      'Nahi, 12 zyada hai, 6 hi bhejo',
      'Haan, confirm kar do',
    ],
    expect: [
      'The existing line is replaced, never duplicated',
      'Agent reads the full order back again with the new quantity',
      'Final order shows 6 pieces',
    ],
  },
  {
    id: 'S5',
    title: 'Retailer asks for 10 boxes instead of 10 pieces',
    tests: 'Unit and quantity understanding',
    retailerId: 'R084',
    setup: 'A1 Kirana Store · Indore · no box size in data',
    lines: [
      'Haan ji, boliye',
      '5 box Parachute 500 ml chahiye',
      'Ek box mein 6 piece hote hain',
      'Haan, 30 piece theek hai, confirm kar do',
    ],
    expect: [
      'Agent never guesses the box size, it asks first',
      'Total pieces are confirmed before anything is added',
      'Order shows 30 pieces, not 5',
    ],
  },
  {
    id: 'S6',
    title: 'Retailer refuses an order but agrees to a callback',
    tests: 'Conversational intelligence',
    retailerId: 'R087',
    setup: 'Mahalaxmi Kirana Store · Mumbai',
    lines: [
      'Haan ji, boliye',
      'Abhi order nahi dena hai, kal 11 baje call kar lena',
      'Haan, theek hai, dhanyavaad',
    ],
    expect: [
      'Agent accepts the refusal politely and does not push',
      'Callback task is created for 11:00 (see Outputs tab)',
      'No order is created',
    ],
  },
]
