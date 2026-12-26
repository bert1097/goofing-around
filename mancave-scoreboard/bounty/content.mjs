// Every word that goes on Bounty. Names, sizes and prices come from product.json, so they are never typed here.
// [first name], [company], [product] and [my name] are filled in by Bounty from the seller's deal.
const usd = (n) => '$' + n.toLocaleString('en-US', { maximumFractionDigits: 2 });

export function content(p) {
  const each = usd(Math.round(p.price / p.leagueSize));
  const smallEach = usd(Math.round(p.smallPrice / p.leagueSize));
  const pay = (price) => usd((price * p.commissionPercent) / 100);

  const listing = {
    name: p.name,
    pitch: 'A walnut-framed stadium scoreboard for the wall that runs your fantasy football matchups live.',
    description: `A ${p.size} scoreboard, ${p.depth} deep, built to order. It has a walnut frame, a painted green face and warm LED windows, so it looks like a ballpark board and not a TV.\n\nThe top screen shows every matchup in the league, with projections. The big numbers are your game. Five lamps a side show how each position is doing against its projection, and they blink when someone scores. The bottom screen runs the plays you care about, with every player's points underneath, and big plays light the board in your color or your opponent's.\n\nSwitch it to any NFL game and the big numbers follow that game, with your fantasy scores beside it. It works with standard and superflex leagues. Owners connect their leagues once with our browser extension. The first season of live data is included.`,
    category: 'Physical product',
    customer: 'Homeowners finishing a game room or bar, the builders and AV installers who do that work, sports bars that host leagues, and leagues chipping in on a trophy.',
    dealSize: p.price,
    pricing: 'One-time',
    commissionType: 'percent',
    commissionValue: p.commissionPercent,
    cycle: '1 to 4 weeks',
    motions: ['Warm network', 'In person', 'Social selling'],
    territory: 'United States',
    materialsUrl: '', // the demo link is in the kit, under Links
    qualified: 'Plays in at least one league, has a finished room with an open wall and an outlet nearby, and has already spent money on that room. For a business: hosts a league or a weekly football crowd.',
    objections: `"I can see this on my phone." So can everyone. This is what the room looks at together.\n\n"It costs as much as a TV." It is furniture that does one thing well. Offer the smaller ${usd(p.smallPrice)} board.\n\n"What about the off-season?" It is quiet from February to August, so sell it for Week 1: order by ${p.orderBy}.`,
  };

  // [section, item]. picture and onePager are made by pack.mjs from the demo.
  const kit = [
    ['guide', { title: 'Start here', useWhen: 'Before your first call', body: `Who to call first: the commissioner of any league you know. They care the most and they know everyone else who does.\n\nThe one question that opens the door: "Where does everyone watch on Sunday?"\n\nWhat happens after a yes: we confirm the wall, the outlet and the size, then build it in ${p.buildWeeks}. We help them connect their leagues when it arrives.\n\nWhat you earn: ${pay(p.price)} on the full-size board, ${pay(p.smallPrice)} on the small one.\n\nWhat not to promise: a date before we confirm it, or that a league site will work before we check it. It is not a TV and it does not show games. Never say it is made or approved by a football league, a team or a fantasy site.` }],
    ['guide', { title: 'Five questions to ask', useWhen: 'On the first call or in person', body: '1. How many leagues are you in, and which one matters most?\n2. Where does everyone watch?\n3. What is on that wall now, and is there an outlet near it?\n4. What was the last thing you bought for that room?\n5. Is this for you, a gift, or the whole league?' }],
    ['scripts', { channel: 'call', title: 'First call', useWhen: 'They play fantasy and have a room for it', body: `Hi [first name], this is [my name]. Quick one: where does your league watch on Sundays?\n\n(Let them answer.)\n\nI ask because I work with [product]. It is a stadium scoreboard for the wall, walnut frame, real LED numbers, and it runs your fantasy matchup live. When your guy scores, the whole board lights up.\n\nCan I send you a picture and a short demo? If you like it, all I need is the size of your wall.` }],
    ['scripts', { channel: 'email', title: 'Intro email to a builder, installer or bar', useWhen: 'After a referral, or when they ask for something in writing', body: `Subject: A scoreboard for the game rooms at [company]\n\nHi [first name],\n\n[Referral] said you are the person to ask about game rooms. [Product] is a wall scoreboard that runs fantasy football matchups live. It has a walnut frame, is ${p.depth} deep, and is built to order.\n\nIt is the piece people walk over to when they come in the room.\n\nThe full size is ${usd(p.price)} and there is a smaller one at ${usd(p.smallPrice)}. A picture is attached.\n\nDo you have a room in progress it would suit?\n\n[My name]` }],
    ['scripts', { channel: 'text', title: 'Text to a commissioner', useWhen: 'You already know them', body: `Hey [first name], got something for the league. It is a real stadium scoreboard for the wall that runs our matchups live. Split ${p.leagueSize} ways it is ${each} each, and the champ keeps it for the year. Want the picture?` }],
    ['scripts', { channel: 'followup', title: 'Follow-up after the picture', useWhen: 'Two days later', body: `Hi [first name],\n\nDid you find a spot for it? If you send me a photo of the wall and a rough width, I can tell you which size fits.\n\nEach board is built to order and takes ${p.buildWeeks}, so ${p.orderBy} is the safe cutoff for Week 1.\n\n[My name]` }],
    ['customer', { file: 'onePager', audience: 'customer', title: 'One-pager', useWhen: 'After a good first call' }],
    ['customer', { file: 'picture', audience: 'customer', title: 'Picture of the board', useWhen: 'Send this first. It does most of the selling' }],
    ['pricing', { title: 'Pricing in one breath', useWhen: 'As soon as they ask', body: `Full size, ${p.size}: ${usd(p.price)}.\nSmall, ${p.smallSize}: ${usd(p.smallPrice)}. One matchup, the lamps and the ticker, without the top screen.\n\nThe first season of live data is included. After that it is ${usd(p.seasonFee)} a season, and you earn nothing on that part.\n\nFor a league of ${p.leagueSize}: ${each} each for the full size, ${smallEach} each for the small one.\n\nNo discounts. If the price is the problem, offer the small one or splitting it with the league.` }],
    ['pricing', { file: 'priceSheet', title: 'Price sheet', useWhen: 'To work out a quote' }],
    ['proof', { audience: 'customer', title: 'Case study: a league trophy that stays on the wall', useWhen: 'They want to know who else has one', body: `The Tuesday Night League (made up for this sample) split one ${p.leagueSize} ways instead of buying another trophy. It hangs at the champion's house, and the draft is held under it.\n\n"Nobody asks what the score is any more. They just look up."` }],
    ['links', { url: p.demoUrl, audience: 'customer', title: 'The website, with a board they can light up', useWhen: 'They want to see it move. Tell them to press My touchdown, then switch to an NFL game' }],
  ];

  const priceSheet = [
    ['Board', 'Size', 'Price', 'You earn', 'Notes'],
    ['Full size', p.size, p.price, (p.price * p.commissionPercent) / 100, 'First season of data included'],
    ['Small', p.smallSize, p.smallPrice, (p.smallPrice * p.commissionPercent) / 100, 'First season of data included'],
    ['Data after the first season', '', p.seasonFee, 0, 'Per season'],
  ].map((r) => r.join(',')).join('\r\n') + '\r\n';

  // Sample customers for Priya, Bounty's sample seller of physical products. All made up.
  const deals = [
    { company: 'The Basement League', contact: 'Omar Reyes', value: p.price, stage: 'won', age: 13, confirmed: true, touches: [['call', `Split ${p.leagueSize} ways. Omar collects the money.`, 12], ['meeting', 'Measured the wall and picked the full size.', 9]] },
    { company: 'Alder & Main Builders', contact: 'Tess Rowan', value: p.price * 2, stage: 'proposal', age: 9, next: 'Check in on the quote', inDays: 1, touches: [['meeting', 'Two basements finishing this spring. She wants one in each.', 6], ['email', 'Sent the quote for two.', 2]] },
    { company: 'Corner Flag Taproom', contact: 'Gus Merrill', value: p.price, stage: 'contacted', age: 4, next: 'Stop by before the lunch rush', inDays: 2, touches: [['call', 'Hosts two leagues. Likes the picture, wants to see the size.', 3]] },
  ];

  const seller = {
    name: p.seller.person,
    email: p.seller.email,
    survey: { company: p.seller.company, website: p.seller.website, about: 'Builds walnut-framed LED scoreboards for home game rooms and bars.', stage: p.seller.stage, sellingToday: p.seller.sellingToday, goal: p.seller.goal },
  };

  const onePager = {
    lines: [`${p.size} full size, ${p.depth} deep, or ${p.smallSize} small`, 'Every matchup in your league across the top, with projections', 'Your fantasy score in big LED numbers, or switch to any NFL game', 'A lamp for each position: ahead, close or behind', 'The plays you care about, and every player\'s points, across the bottom', 'Lights up when your player scores, or theirs'],
    price: `${usd(p.price)} full size. ${usd(p.smallPrice)} small. First season of live data included, then ${usd(p.seasonFee)} a season.`,
    split: `Buying it as a league of ${p.leagueSize}? That is ${each} each.`,
    order: `Built to order in ${p.buildWeeks}. Order by ${p.orderBy} for Week 1.`,
  };
  return { listing, kit, priceSheet, deals, seller, onePager };
}
