# B run 1 decisions with source context (no gold)

## mammotab-liberal

Convention: A table cell “Liberal” links to the entity it denotes in its table: read the column header, the caption and the rest of the row to decide which of the same-named entities (for example a place, a sports team, a national team or a political party) the row means. When the table does not establish which one, the cell stays as it is.

- `mammotab:LMWTTRPK:29:2` **abstain_context_uncertain** · baseline entity:Q241149 (Liberal Party of Australia) → None (None)
  - context: [table LMWTTRPK row 29 · caption: — · column: 'Party'] Year=1965 | Member=Herbert Ludbrook | Party=Liberal | Member=Jock Granter | Party=Liberal
  - P2: uncertain / not_run  — “Liberal” is a political affiliation in the Party column, associated in this 1965 row with Herbert Ludbrook and Jock Granter.
- `mammotab:LMWTTRPK:29:4` **abstain_context_uncertain** · baseline entity:Q241149 (Liberal Party of Australia) → None (None)
  - context: [table LMWTTRPK row 29 · caption: — · column: 'Party'] Year=1965 | Member=Herbert Ludbrook | Party=Liberal | Member=Jock Granter | Party=Liberal
  - P2: uncertain / not_run  — “Liberal” is a political affiliation in the Party column, associated in this 1965 row with Herbert Ludbrook and Jock Granter.
- `mammotab:LMWTTRPK:30:2` **abstain_context_uncertain** · baseline entity:Q241149 (Liberal Party of Australia) → None (None)
  - context: [table LMWTTRPK row 30 · caption: — · column: 'Party'] Year=1967 | Member=Fred Grimwade | Party=Liberal | Member=Jock Granter | Party=Liberal
  - P2: uncertain / not_run  — “Liberal” is a political affiliation in the Party column, associated in this 1967 row with Fred Grimwade and Jock Granter.
- `mammotab:LMWTTRPK:30:4` **abstain_context_uncertain** · baseline entity:Q241149 (Liberal Party of Australia) → None (None)
  - context: [table LMWTTRPK row 30 · caption: — · column: 'Party'] Year=1967 | Member=Fred Grimwade | Party=Liberal | Member=Jock Granter | Party=Liberal
  - P2: uncertain / not_run  — “Liberal” is a political affiliation in the Party column, associated in this 1967 row with Fred Grimwade and Jock Granter.
- `mammotab:LMWTTRPK:31:2` **abstain_context_uncertain** · baseline entity:Q23640797 (Australian Liberal Party) → None (None)
  - context: [table LMWTTRPK row 31 · caption: — · column: 'Party'] Year=1970 | Member=Fred Grimwade | Party=Liberal | Member=Jock Granter | Party=Liberal
  - P2: uncertain / not_run  — “Liberal” is a political affiliation in the Party column, associated in this 1970 row with Fred Grimwade and Jock Granter.
- `mammotab:LMWTTRPK:31:4` **abstain_context_uncertain** · baseline entity:Q23640797 (Australian Liberal Party) → None (None)
  - context: [table LMWTTRPK row 31 · caption: — · column: 'Party'] Year=1970 | Member=Fred Grimwade | Party=Liberal | Member=Jock Granter | Party=Liberal
  - P2: uncertain / not_run  — “Liberal” is a political affiliation in the Party column, associated in this 1970 row with Fred Grimwade and Jock Granter.
- `mammotab:LMWTTRPK:32:2` **abstain_context_uncertain** · baseline entity:Q241149 (Liberal Party of Australia) → None (None)
  - context: [table LMWTTRPK row 32 · caption: — · column: 'Party'] Year=1973 | Member=Fred Grimwade | Party=Liberal | Member=Jock Granter | Party=Liberal
  - P2: uncertain / not_run  — “Liberal” is a political affiliation in the Party column, associated in this 1973 row with Fred Grimwade and Jock Granter.
- `mammotab:LMWTTRPK:32:4` **abstain_context_uncertain** · baseline entity:Q241149 (Liberal Party of Australia) → None (None)
  - context: [table LMWTTRPK row 32 · caption: — · column: 'Party'] Year=1973 | Member=Fred Grimwade | Party=Liberal | Member=Jock Granter | Party=Liberal
  - P2: uncertain / not_run  — “Liberal” is a political affiliation in the Party column, associated in this 1973 row with Fred Grimwade and Jock Granter.
- `mammotab:LMWTTRPK:33:2` **retained_already_target** · baseline entity:Q241149 (Liberal Party of Australia) → None (None)
  - context: [table LMWTTRPK row 33 · caption: — · column: 'Party'] Year=1976 | Member=Fred Grimwade | Party=Liberal | Member=Bruce Reid | Party=Liberal
  - P2: applies / selected Q241149 — “Liberal” denotes the Australian political party affiliation shown for the members in this 1976 row.
- `mammotab:LMWTTRPK:33:4` **retained_already_target** · baseline entity:Q241149 (Liberal Party of Australia) → None (None)
  - context: [table LMWTTRPK row 33 · caption: — · column: 'Party'] Year=1976 | Member=Fred Grimwade | Party=Liberal | Member=Bruce Reid | Party=Liberal
  - P2: applies / selected Q241149 — “Liberal” denotes the Australian political party affiliation shown for the members in this 1976 row.
- `mammotab:LMWTTRPK:34:2` **proposed_repair** · baseline entity:Q23640797 (Australian Liberal Party) → entity:Q241149 (Liberal Party of Australia)
  - context: [table LMWTTRPK row 34 · caption: — · column: 'Party'] Year=1979 | Member=John Radford | Party=Liberal | Member=Bruce Reid | Party=Liberal
  - P2: applies / selected Q241149 — “Liberal” denotes the Australian political party affiliation shown for the members in this 1979 row, not the earlier historical party called the Australian Liberal Party.
- `mammotab:LMWTTRPK:34:4` **proposed_repair** · baseline entity:Q23640797 (Australian Liberal Party) → entity:Q241149 (Liberal Party of Australia)
  - context: [table LMWTTRPK row 34 · caption: — · column: 'Party'] Year=1979 | Member=John Radford | Party=Liberal | Member=Bruce Reid | Party=Liberal
  - P2: applies / selected Q241149 — “Liberal” denotes the Australian political party affiliation shown for the members in this 1979 row, not the earlier historical party called the Australian Liberal Party.
- `mammotab:LMWTTRPK:35:2` **retained_already_target** · baseline entity:Q241149 (Liberal Party of Australia) → None (None)
  - context: [table LMWTTRPK row 35 · caption: — · column: 'Party'] Year=1982 | Member=John Radford | Party=Liberal | Member=Bruce Reid | Party=Liberal
  - P2: applies / selected Q241149 — “Liberal” denotes the Australian political party affiliation shown for the members in this 1982 row.
- `mammotab:LMWTTRPK:35:4` **retained_already_target** · baseline entity:Q241149 (Liberal Party of Australia) → None (None)
  - context: [table LMWTTRPK row 35 · caption: — · column: 'Party'] Year=1982 | Member=John Radford | Party=Liberal | Member=Bruce Reid | Party=Liberal
  - P2: applies / selected Q241149 — “Liberal” denotes the Australian political party affiliation shown for the members in this 1982 row.
- `mammotab:LMWTTRPK:36:4` **retained_already_target** · baseline entity:Q241149 (Liberal Party of Australia) → None (None)
  - context: [table LMWTTRPK row 36 · caption: — · column: 'Party'] Year=1985 | Member= | Party= | Member=Bruce Reid | Party=Liberal
  - P2: applies / selected Q241149 — “Liberal” denotes Bruce Reid's Australian political party affiliation in 1985.
- `mammotab:NFTEGAUE:18:2` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 18 · caption: — · column: 'Party'] Election=1859 | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=Lord John Russell | Party=Liberal | Member=Sir James Duke, Bt | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” denotes the British Liberal Party in the 1859 election row containing prominent British parliamentary members.
- `mammotab:NFTEGAUE:18:4` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 18 · caption: — · column: 'Party'] Election=1859 | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=Lord John Russell | Party=Liberal | Member=Sir James Duke, Bt | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” denotes the British Liberal Party as the political affiliation of Baron Lionel de Rothschild in the 1859 election row.
- `mammotab:NFTEGAUE:18:6` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 18 · caption: — · column: 'Party'] Election=1859 | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=Lord John Russell | Party=Liberal | Member=Sir James Duke, Bt | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” denotes the British Liberal Party as the political affiliation of Lord John Russell in the 1859 election row.
- `mammotab:NFTEGAUE:19:2` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 19 · caption: — · column: 'Party'] Election=1861 by-election | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=Western Wood | Party=Liberal | Member=Sir James Duke, Bt | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” denotes the British Liberal Party as the political affiliation of Robert Wigram Crawford in the 1861 by-election row.
- `mammotab:NFTEGAUE:19:4` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 19 · caption: — · column: 'Party'] Election=1861 by-election | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=Western Wood | Party=Liberal | Member=Sir James Duke, Bt | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” denotes the British Liberal Party as the political affiliation of Baron Lionel de Rothschild in the 1861 by-election row.
- `mammotab:NFTEGAUE:19:6` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 19 · caption: — · column: 'Party'] Election=1861 by-election | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=Western Wood | Party=Liberal | Member=Sir James Duke, Bt | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” denotes the British Liberal Party as the political affiliation of Western Wood in the 1861 by-election row.
- `mammotab:NFTEGAUE:20:2` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 20 · caption: — · column: 'Party'] Election=1863 by-election | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=George Goschen | Party=Liberal | Member=Sir James Duke, Bt | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” denotes the British Liberal Party as the political affiliation of Robert Wigram Crawford in the 1863 by-election row.
- `mammotab:NFTEGAUE:20:4` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 20 · caption: — · column: 'Party'] Election=1863 by-election | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=George Goschen | Party=Liberal | Member=Sir James Duke, Bt | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” denotes the British Liberal Party as the political affiliation of Baron Lionel de Rothschild in the 1863 by-election row.
- `mammotab:NFTEGAUE:20:6` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 20 · caption: — · column: 'Party'] Election=1863 by-election | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=George Goschen | Party=Liberal | Member=Sir James Duke, Bt | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” denotes the British Liberal Party as the political affiliation of George Goschen in the 1863 by-election row.
- `mammotab:NFTEGAUE:21:2` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 21 · caption: — · column: 'Party'] Election=1865 | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=George Goschen | Party=Liberal | Member=William Lawrence | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” is a party affiliation in the 1865 election row and is paired with Robert Wigram Crawford; the historical British context denotes the Liberal Party of the United Kingdom.
- `mammotab:NFTEGAUE:21:4` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 21 · caption: — · column: 'Party'] Election=1865 | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=George Goschen | Party=Liberal | Member=William Lawrence | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” is a party affiliation in the 1865 election row and is paired with Baron Lionel de Rothschild; the historical British context denotes the Liberal Party of the United Kingdom.
- `mammotab:NFTEGAUE:21:6` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 21 · caption: — · column: 'Party'] Election=1865 | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=George Goschen | Party=Liberal | Member=William Lawrence | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” is a party affiliation in the 1865 election row and is paired with George Goschen; the historical British context denotes the Liberal Party of the United Kingdom.
- `mammotab:NFTEGAUE:22:2` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 22 · caption: — · column: 'Party'] Election=1868 | Member=Robert Wigram Crawford | Party=Liberal | Member=Charles Bell | Party=Conservative Party (UK) | Member=George Goschen | Party=Liberal | Member=William Lawrence | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” is a party affiliation in the 1868 election row and is paired with Robert Wigram Crawford. The same row explicitly names the Conservative Party (UK), establishing a United Kingdom political context and distingu
- `mammotab:NFTEGAUE:22:6` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 22 · caption: — · column: 'Party'] Election=1868 | Member=Robert Wigram Crawford | Party=Liberal | Member=Charles Bell | Party=Conservative Party (UK) | Member=George Goschen | Party=Liberal | Member=William Lawrence | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” is a party affiliation in the 1868 election row and is paired with George Goschen. The row's explicit reference to the Conservative Party (UK) establishes that this is the historical Liberal Party of the United
- `mammotab:NFTEGAUE:23:2` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 23 · caption: — · column: 'Party'] Election=1869 by-election | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=George Goschen | Party=Liberal | Member=William Lawrence | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” is a party affiliation in the 1869 by-election row and is paired with Robert Wigram Crawford; the named historical British politicians establish the historical Liberal Party of the United Kingdom.
- `mammotab:NFTEGAUE:23:4` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 23 · caption: — · column: 'Party'] Election=1869 by-election | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=George Goschen | Party=Liberal | Member=William Lawrence | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” is a party affiliation in the 1869 by-election row and is paired with Baron Lionel de Rothschild; the named historical British politicians establish the historical Liberal Party of the United Kingdom.
- `mammotab:NFTEGAUE:23:6` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 23 · caption: — · column: 'Party'] Election=1869 by-election | Member=Robert Wigram Crawford | Party=Liberal | Member=Baron Lionel de Rothschild | Party=Liberal | Member=George Goschen | Party=Liberal | Member=William Lawrence | ?=Liberal
  - P2: applies / selected Q622441 — “Liberal” is a party affiliation in the 1869 by-election row and is paired with George Goschen; the named historical British politicians establish the historical Liberal Party of the United Kingdom.
- `mammotab:NFTEGAUE:24:6` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 24 · caption: — · column: 'Party'] Election=1874 | Member=William Cotton | Party=United Kingdom Conservative Party | Member=Philip Twells | Party=Conservative | Member=George Goschen | Party=Liberal | Member=John Hubbard | ?=UK Conservative Party
  - P2: applies / selected Q622441 — “Liberal” is a political-party affiliation in a UK parliamentary election row and denotes the British Liberal Party.
- `mammotab:NFTEGAUE:25:6` **retained_already_target** · baseline entity:Q622441 (Liberal Party) → None (None)
  - context: [table NFTEGAUE row 25 · caption: — · column: 'Party'] Election=1880 | Member=William Cotton | Party=Conservative | Member=Sir Robert Fowler, Bt | Party=Conservative | Member=William Lawrence | Party=Liberal | Member=John Hubbard | ?=Conservatives
  - P2: applies / selected Q622441 — “Liberal” is a political-party affiliation in a UK parliamentary election row and denotes the British Liberal Party.
- `mammotab:SPH0U0ZG:0:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 0 · caption: — · column: 'Party'] Electoral district=Algoma East | Name=Lester B. Pearson | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” denotes Lester B. Pearson’s Canadian federal political party, the Liberal Party of Canada.
- `mammotab:SPH0U0ZG:14:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 14 · caption: — · column: 'Party'] Electoral district=Essex East | Name=Paul Martin Sr. | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” denotes Paul Martin Sr.’s Canadian federal political party, the Liberal Party of Canada.
- `mammotab:SPH0U0ZG:16:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 16 · caption: — · column: 'Party'] Electoral district=Essex West | Name=Herb Gray | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” denotes Herb Gray’s Canadian federal political party, the Liberal Party of Canada.
- `mammotab:SPH0U0ZG:17:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 17 · caption: — · column: 'Party'] Electoral district=Fort William | Name=Hubert Badanai | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” denotes Hubert Badanai’s Canadian federal political party, the Liberal Party of Canada.
- `mammotab:SPH0U0ZG:18:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 18 · caption: — · column: 'Party'] Electoral district=Glengarry—Prescott | Name=Viateur Éthier | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” is the political affiliation of Viateur Éthier in the Canadian electoral district Glengarry—Prescott.
- `mammotab:SPH0U0ZG:1:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 1 · caption: — · column: 'Party'] Electoral district=Algoma West | Name=George Ewart Nixon | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” denotes George Ewart Nixon’s Canadian federal political party, the Liberal Party of Canada.
- `mammotab:SPH0U0ZG:29:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 29 · caption: — · column: 'Party'] Electoral district=High Park | Name=Pat Cameron | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” is the political affiliation of Pat Cameron in the Canadian electoral district High Park.
- `mammotab:SPH0U0ZG:32:2` **proposed_repair** · baseline nil: (None) → entity:Q138345 (Liberal Party of Canada)
  - context: [table SPH0U0ZG row 32 · caption: — · column: 'Party'] Electoral district=Kent | Name=Sidney LeRoi Clunis | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” is the political affiliation of Sidney LeRoi Clunis in the Canadian electoral district Kent.
- `mammotab:SPH0U0ZG:33:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 33 · caption: — · column: 'Party'] Electoral district=Kingston | Name=Edgar Benson | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” is the political affiliation of Edgar Benson in the Canadian electoral district Kingston.
- `mammotab:SPH0U0ZG:34:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 34 · caption: — · column: 'Party'] Electoral district=Lambton—Kent | Name=John Wesley Burgess | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” is the political affiliation of John Wesley Burgess in the Canadian electoral district Lambton—Kent.
- `mammotab:SPH0U0ZG:35:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 35 · caption: — · column: 'Party'] Electoral district=Lambton West | Name=Walter Frank Foy | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” is the political affiliation of Walter Frank Foy in the Canadian electoral district Lambton West.
- `mammotab:SPH0U0ZG:38:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 38 · caption: — · column: 'Party'] Electoral district=Lincoln | Name=James Carroll Patrick Mcnulty | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” is the political affiliation of James Carroll Patrick Mcnulty in the Canadian electoral district Lincoln.
- `mammotab:SPH0U0ZG:3:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 3 · caption: — · column: 'Party'] Electoral district=Brant—Haldimand | Name=Lawrence Pennell | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” denotes Lawrence Pennell’s Canadian federal political party, the Liberal Party of Canada.
- `mammotab:SPH0U0ZG:42:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 42 · caption: — · column: 'Party'] Electoral district=Niagara Falls | Name=Judy LaMarsh | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” is the political affiliation of Judy LaMarsh in the Canadian electoral district Niagara Falls.
- `mammotab:SPH0U0ZG:43:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 43 · caption: — · column: 'Party'] Electoral district=Nickel Belt | Name=Osias Godin | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies Osias Godin's political party in the Nickel Belt electoral-district row.
- `mammotab:SPH0U0ZG:44:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 44 · caption: — · column: 'Party'] Electoral district=Nipissing | Name=Jack Garland | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies Jack Garland's political party in the Nipissing electoral-district row.
- `mammotab:SPH0U0ZG:48:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 48 · caption: — · column: 'Party'] Electoral district=Ottawa East | Name=Jean-Thomas Richard | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies Jean-Thomas Richard's political party in the Ottawa East electoral-district row.
- `mammotab:SPH0U0ZG:51:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 51 · caption: — · column: 'Party'] Electoral district=Parkdale | Name=Stanley Haidasz | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies Stanley Haidasz's political party in the Parkdale electoral-district row.
- `mammotab:SPH0U0ZG:58:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 58 · caption: — · column: 'Party'] Electoral district=Renfrew North | Name=James Moffat Forgie | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies James Moffat Forgie's political party in the Renfrew North electoral-district row.
- `mammotab:SPH0U0ZG:61:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 61 · caption: — · column: 'Party'] Electoral district=Russell | Name=Paul Tardif | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies Paul Tardif's political party in the Russell electoral-district row.
- `mammotab:SPH0U0ZG:62:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 62 · caption: — · column: 'Party'] Electoral district=St. Paul's | Name=Ian Wahn | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies Ian Wahn's political party in the St. Paul's electoral-district row.
- `mammotab:SPH0U0ZG:65:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 65 · caption: — · column: 'Party'] Electoral district=Spadina | Name=Sylvester Perry Ryan | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies Sylvester Perry Ryan's political party in the Spadina electoral-district row.
- `mammotab:SPH0U0ZG:67:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 67 · caption: — · column: 'Party'] Electoral district=Sudbury | Name=Rodger Mitchell | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies Rodger Mitchell's political party in the Sudbury electoral district: the Liberal Party of Canada.
- `mammotab:SPH0U0ZG:74:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 74 · caption: — · column: 'Party'] Electoral district=Welland | Name=William Hector McMillan | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies William Hector McMillan's political party in the Welland electoral district: the Liberal Party of Canada.
- `mammotab:SPH0U0ZG:78:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 78 · caption: — · column: 'Party'] Electoral district=York Centre | Name=James Edgar Walker | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies James Edgar Walker's political party in the York Centre electoral district: the Liberal Party of Canada.
- `mammotab:SPH0U0ZG:79:2` **retained_already_target** · baseline entity:Q138345 (Liberal Party of Canada) → None (None)
  - context: [table SPH0U0ZG row 79 · caption: — · column: 'Party'] Electoral district=York East | Name=Steven Otto | Party=Liberal
  - P2: applies / selected Q138345 — “Liberal” identifies Steven Otto's political party in the York East electoral district: the Liberal Party of Canada.

## mammotab-los-angeles

Convention: A table cell “Los Angeles” links to the entity it denotes in its table: read the column header, the caption and the rest of the row to decide which of the same-named entities (for example a place, a sports team, a national team or a political party) the row means. When the table does not establish which one, the cell stays as it is.

- `mammotab:2YJWEWJG:30:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table 2YJWEWJG row 30 · caption: — · column: 'City'] Date=23 June 2009 | City=Los Angeles | Country=United States | Venue=Henry Fonda Theater
  - P2: applies / selected Q65 — “Los Angeles” is the city associated with the United States tour date and Henry Fonda Theater, not a team or other same-named entity.
- `mammotab:7E6XS9QL:2:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table 7E6XS9QL row 2 · caption: — · column: 'Leg 1 - North America'] Leg 1 - North America=22 August 2015 | Leg 1 - North America=Los Angeles | Leg 1 - North America=United States | Leg 1 - North America=Shrine Auditorium
  - P2: applies / selected Q65 — In this North American tour row, “Los Angeles” denotes the United States city associated with the Shrine Auditorium.
- `mammotab:9GAVCUPC:8:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table 9GAVCUPC row 8 · caption: — · column: 'North America Sources for tour dates in North America:\n*\n*\n*'] North America Sources for tour dates in North America:
*
*
*=October 31, 2017 | North America Sources for tour dates in North America:
*
*
*=Los Angeles | North America Sources for tour dates in North America:
*
*
*=United States | North America Sources for tour dates in North America:
*
*
*=The Fonda Theatre
  - P2: applies / selected Q65 — In this North American tour-date row, “Los Angeles” denotes the United States city associated with The Fonda Theatre.
- `mammotab:9GAVCUPC:9:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table 9GAVCUPC row 9 · caption: — · column: 'North America Sources for tour dates in North America:\n*\n*\n*'] North America Sources for tour dates in North America:
*
*
*=November 1, 2017 | North America Sources for tour dates in North America:
*
*
*=Los Angeles | North America Sources for tour dates in North America:
*
*
*=United States | North America Sources for tour dates in North America:
*
*
*=The Fonda Theatre
  - P2: applies / selected Q65 — In this North American tour-date row, “Los Angeles” denotes the United States city associated with The Fonda Theatre.
- `mammotab:CUHNYSVE:77:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table CUHNYSVE row 77 · caption: — · column: 'City'] Country=United States | City=Los Angeles | Airport=Los Angeles International Airport
  - P2: applies / selected Q65 — “Los Angeles” appears under the City header and denotes the United States city served by Los Angeles International Airport.
- `mammotab:DID22HKQ:55:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table DID22HKQ row 55 · caption: — · column: 'City'] Date=8 March 2013 | City=Los Angeles | Country=United States | Venue=Los Angeles State Historic Park
  - P2: applies / selected Q65 — “Los Angeles” is the city for the United States event at Los Angeles State Historic Park.
- `mammotab:DID22HKQ:56:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table DID22HKQ row 56 · caption: — · column: 'City'] Date=9 March 2013 | City=Los Angeles | Country=United States | Venue=Los Angeles State Historic Park
  - P2: applies / selected Q65 — “Los Angeles” is the city for the United States event at Los Angeles State Historic Park.
- `mammotab:DV8WZBMM:13:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table DV8WZBMM row 13 · caption: — · column: 'North America Boxscore:\n*'] North America Boxscore:
*=June 25, 2019 | North America Boxscore:
*=Los Angeles | ?=United States | North America Boxscore:
*=Hollywood Bowl
  - P2: applies / selected Q65 — In this North American box-score row, “Los Angeles” denotes the United States city associated with the Hollywood Bowl.
- `mammotab:FGOFW6GX:69:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table FGOFW6GX row 69 · caption: — · column: 'City'] Country=United States | City=Los Angeles | Airport=Los Angeles International Airport
  - P2: applies / selected Q65 — “Los Angeles” denotes the city in California, United States, associated with Los Angeles International Airport.
- `mammotab:FXEKOESJ:17:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table FXEKOESJ row 17 · caption: — · column: 'Leg 1 - United Kingdom & Ireland'] Leg 1 - United Kingdom & Ireland=19 November 2022 | Leg 1 - United Kingdom & Ireland=Los Angeles | Leg 1 - United Kingdom & Ireland=United States | Leg 1 - United Kingdom & Ireland=Hollywood Palladium | Leg 1 - United Kingdom & Ireland=Lauren Aquilina
  - P2: applies / selected Q65 — “Los Angeles” denotes the United States city hosting the tour performance at the Hollywood Palladium on 19 November 2022.
- `mammotab:IBAJX44L:31:2` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table IBAJX44L row 31 · caption: — · column: 'City'] Country=United States | Division=California | City=Los Angeles | Website=https://data.lacity.org/ | Portal Solution=Socrata
  - P2: applies / selected Q65 — “Los Angeles” denotes the city in California, United States, whose civic data website is data.lacity.org.
- `mammotab:MFTOJ0HX:21:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table MFTOJ0HX row 21 · caption: — · column: 'Leg 1 - North America'] Leg 1 - North America=September 9, 2022 | Leg 1 - North America=Los Angeles | Leg 1 - North America=United States | Leg 1 - North America=Greek Theatre
  - P2: applies / selected Q65 — “Los Angeles” denotes the United States city hosting the North American tour performance at the Greek Theatre on September 9, 2022.
- `mammotab:NEZ8GQWM:71:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table NEZ8GQWM row 71 · caption: — · column: 'City'] ?=United States | City=Los Angeles | Airport=Los Angeles International Airport
  - P2: applies / selected Q65 — “Los Angeles” denotes the United States city associated with Los Angeles International Airport.
- `mammotab:NILL1LWO:56:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table NILL1LWO row 56 · caption: — · column: 'Australia'] Australia=8 October 2011 | Australia=Los Angeles | Australia=United States | Australia=Staples Center
  - P2: applies / selected Q65 — “Los Angeles” denotes the United States city hosting the event at Staples Center on 8 October 2011.
- `mammotab:OHWD9IRM:4:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table OHWD9IRM row 4 · caption: List of concerts, showing date, city, country and venue · column: 'North America'] North America=October 12, 2017 | North America=Los Angeles | North America=United States | North America=Wiltern Theatre
  - P2: applies / selected Q65 — “Los Angeles” denotes the United States city listed as the location of a concert at Wiltern Theatre on October 12, 2017.
- `mammotab:RQ5LMY86:5:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table RQ5LMY86 row 5 · caption: — · column: 'North America'] North America=April 23, 2015 | North America=Los Angeles | North America=United States | North America=The Wiltern
  - P2: applies / selected Q65 — “Los Angeles” denotes the United States city hosting the event at The Wiltern on April 23, 2015.
- `mammotab:RQ5LMY86:6:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table RQ5LMY86 row 6 · caption: — · column: 'North America'] North America=April 24, 2015 | North America=Los Angeles | North America=the U.S. | North America=The Wiltern
  - P2: applies / selected Q65 — Los Angeles denotes the city in California associated with the U.S. venue The Wiltern.
- `mammotab:SDQMMGHJ:10:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 10 · caption: — · column: 'NL West'] Year=2004 | AL East=New York | AL Central=Minnesota | AL West=Anaheim | NL East=Atlanta | NL Central=St. Louis | NL West=Los Angeles
  - P2: applies / selected Q334634 — Los Angeles denotes the National League West baseball division winner for 2004, the Los Angeles Dodgers.
- `mammotab:SDQMMGHJ:11:3` **retained_already_target** · baseline entity:Q743309 (Los Angeles Angels) → None (None)
  - context: [table SDQMMGHJ row 11 · caption: — · column: 'AL West'] Year=2005 | AL East=New York | AL Central=Chicago | AL West=Los Angeles | NL East=Atlanta | NL Central=St. Louis | NL West=San Diego
  - P2: applies / selected Q743309 — Los Angeles denotes the American League West baseball division winner for 2005, the Los Angeles Angels.
- `mammotab:SDQMMGHJ:13:3` **proposed_repair** · baseline entity:Q334634 (Los Angeles Dodgers) → entity:Q743309 (Los Angeles Angels)
  - context: [table SDQMMGHJ row 13 · caption: — · column: 'AL West'] Year=2007 | AL East=Boston | AL Central=Cleveland | AL West=Los Angeles | NL East=Philadelphia | NL Central=Chicago | NL West=Arizona
  - P2: applies / selected Q743309 — Los Angeles denotes the American League West baseball division winner for 2007, the Los Angeles Angels, not the Dodgers.
- `mammotab:SDQMMGHJ:14:3` **retained_already_target** · baseline entity:Q743309 (Los Angeles Angels) → None (None)
  - context: [table SDQMMGHJ row 14 · caption: — · column: 'AL West'] Year=2008 | AL East=Tampa Bay | AL Central=Chicago | AL West=Los Angeles | NL East=Philadelphia | NL Central=Chicago | NL West=Los Angeles
  - P2: applies / selected Q743309 — The Los Angeles entry in the AL West column denotes the Los Angeles Angels, distinguished from the Los Angeles Dodgers appearing in the NL West column of the same 2008 row.
- `mammotab:SDQMMGHJ:14:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 14 · caption: — · column: 'NL West'] Year=2008 | AL East=Tampa Bay | AL Central=Chicago | AL West=Los Angeles | NL East=Philadelphia | NL Central=Chicago | NL West=Los Angeles
  - P2: applies / selected Q334634 — The Los Angeles entry in the NL West column denotes the Los Angeles Dodgers, distinguished from the Los Angeles Angels appearing in the AL West column of the same 2008 row.
- `mammotab:SDQMMGHJ:15:3` **proposed_repair** · baseline entity:Q334634 (Los Angeles Dodgers) → entity:Q743309 (Los Angeles Angels)
  - context: [table SDQMMGHJ row 15 · caption: — · column: 'AL West'] Year=2009 | AL East=New York | AL Central=Minnesota | AL West=Los Angeles | NL East=Philadelphia | NL Central=St. Louis | NL West=Los Angeles
  - P2: applies / selected Q743309 — The Los Angeles entry in the AL West column denotes the Los Angeles Angels, not the Dodgers represented by Los Angeles in the NL West column.
- `mammotab:SDQMMGHJ:15:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 15 · caption: — · column: 'NL West'] Year=2009 | AL East=New York | AL Central=Minnesota | AL West=Los Angeles | NL East=Philadelphia | NL Central=St. Louis | NL West=Los Angeles
  - P2: applies / selected Q334634 — “Los Angeles” is the National League West baseball division winner for 2009, denoting the Los Angeles Dodgers rather than the city.
- `mammotab:SDQMMGHJ:19:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 19 · caption: — · column: 'NL West'] Year=2013 | AL East=Boston | AL Central=Detroit | AL West=Oakland | NL East=Atlanta | NL Central=St. Louis | NL West=Los Angeles
  - P2: applies / selected Q334634 — “Los Angeles” is the National League West baseball division winner for 2013, denoting the Los Angeles Dodgers.
- `mammotab:SDQMMGHJ:1:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 1 · caption: — · column: 'NL West'] Year=1995 | AL East=Boston | AL Central=Cleveland | AL West=Seattle | NL East=Atlanta | NL Central=Cincinnati | NL West=Los Angeles
  - P2: applies / selected Q334634 — Los Angeles denotes the National League West baseball division winner for 1995, the Los Angeles Dodgers.
- `mammotab:SDQMMGHJ:20:3` **retained_already_target** · baseline entity:Q743309 (Los Angeles Angels) → None (None)
  - context: [table SDQMMGHJ row 20 · caption: — · column: 'AL West'] Year=2014 | AL East=Baltimore | AL Central=Detroit | AL West=Los Angeles | NL East=Washington | NL Central=St. Louis | NL West=Los Angeles
  - P2: applies / selected Q743309 — “Los Angeles” is the American League West baseball division winner for 2014, denoting the Los Angeles Angels rather than the city or the Dodgers.
- `mammotab:SDQMMGHJ:20:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 20 · caption: — · column: 'NL West'] Year=2014 | AL East=Baltimore | AL Central=Detroit | AL West=Los Angeles | NL East=Washington | NL Central=St. Louis | NL West=Los Angeles
  - P2: applies / selected Q334634 — “Los Angeles” is the National League West baseball division winner for 2014, denoting the Los Angeles Dodgers rather than the city or the Angels.
- `mammotab:SDQMMGHJ:21:6` **proposed_repair** · baseline entity:Q65 (Los Angeles) → entity:Q334634 (Los Angeles Dodgers)
  - context: [table SDQMMGHJ row 21 · caption: — · column: 'NL West'] Year=2015 | AL East=Toronto | AL Central=Kansas City | AL West=Texas | NL East=New York | NL Central=St. Louis | NL West=Los Angeles
  - P2: applies / selected Q334634 — “Los Angeles” is the National League West baseball division winner for 2015, denoting the Los Angeles Dodgers rather than the city.
- `mammotab:SDQMMGHJ:22:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 22 · caption: — · column: 'NL West'] Year=2016 | AL East=Boston | AL Central=Cleveland | AL West=Texas | NL East=Washington | NL Central=Chicago | NL West=Los Angeles
  - P2: applies / selected Q334634 — “Los Angeles” is the National League West baseball division winner for 2016, denoting the Los Angeles Dodgers.
- `mammotab:SDQMMGHJ:23:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 23 · caption: — · column: 'NL West'] Year=2017 | AL East=Boston | AL Central=Cleveland | AL West=Houston | NL East=Washington | NL Central=Chicago | NL West=Los Angeles
  - P2: applies / selected Q334634 — “Los Angeles” is the National League West baseball division winner for 2017, denoting the Los Angeles Dodgers.
- `mammotab:SDQMMGHJ:24:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 24 · caption: — · column: 'NL West'] Year=2018 | AL East=Boston | AL Central=Cleveland | AL West=Houston | NL East=Atlanta | NL Central=Milwaukee | NL West=Los Angeles
  - P2: applies / selected Q334634 — “Los Angeles” is the National League West baseball division winner for 2018, denoting the Los Angeles Dodgers.
- `mammotab:SDQMMGHJ:25:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 25 · caption: — · column: 'NL West'] Year=2019 | AL East=New York | AL Central=Minnesota | AL West=Houston | NL East=Atlanta | NL Central=St. Louis | NL West=Los Angeles
  - P2: applies / selected Q334634 — “Los Angeles” denotes the Los Angeles Dodgers as the 2019 NL West team listed in a table of baseball division results.
- `mammotab:SDQMMGHJ:26:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 26 · caption: — · column: 'NL West'] Year=2020 | AL East=Tampa Bay | AL Central=Minnesota | AL West=Oakland | NL East=Atlanta | NL Central=Chicago | NL West=Los Angeles
  - P2: applies / selected Q334634 — “Los Angeles” denotes the Los Angeles Dodgers as the 2020 NL West team listed in a table of baseball division results.
- `mammotab:SDQMMGHJ:28:6` **retained_already_target** · baseline entity:Q334634 (Los Angeles Dodgers) → None (None)
  - context: [table SDQMMGHJ row 28 · caption: — · column: 'NL West'] Year=2022 | AL East=New York | AL Central=Cleveland | AL West=Houston | NL East=Atlanta | NL Central=St. Louis | NL West=Los Angeles
  - P2: applies / selected Q334634 — “Los Angeles” denotes the Los Angeles Dodgers as the 2022 NL West team listed in a table of baseball division results.
- `mammotab:SVAUIUOO:18:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table SVAUIUOO row 18 · caption: — · column: 'City'] Theatre Name=Center Theatre Group | City=Los Angeles | State=CA
  - P2: applies / selected Q65 — “Los Angeles” is the California city associated with Center Theatre Group.
- `mammotab:SVAUIUOO:30:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table SVAUIUOO row 30 · caption: — · column: 'City'] Theatre Name=Geffen Playhouse | City=Los Angeles | State=CA
  - P2: applies / selected Q65 — “Los Angeles” is the California city associated with Geffen Playhouse.
- `mammotab:WU2R42UI:27:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table WU2R42UI row 27 · caption: — · column: 'North America (Leg one)'] North America (Leg one)=26 November 2016 | North America (Leg one)=Los Angeles | ?=United States | North America (Leg one)=Microsoft Theater
  - P2: applies / selected Q65 — “Los Angeles” denotes the United States city where the 26 November 2016 event at Microsoft Theater occurred.
- `mammotab:WU2R42UI:28:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table WU2R42UI row 28 · caption: — · column: 'North America (Leg one)'] North America (Leg one)=27 November 2016 | North America (Leg one)=Los Angeles | ?=United States | North America (Leg one)=Shrine Auditorium
  - P2: applies / selected Q65 — “Los Angeles” denotes the United States city where the 27 November 2016 event at Shrine Auditorium occurred.
- `mammotab:WU2R42UI:29:1` **retained_already_target** · baseline entity:Q65 (Los Angeles) → None (None)
  - context: [table WU2R42UI row 29 · caption: — · column: 'North America (Leg one)'] North America (Leg one)=28 November 2016 | North America (Leg one)=Los Angeles | ?=United States | North America (Leg one)=Shrine Auditorium
  - P2: applies / selected Q65 — “Los Angeles” denotes the United States city where the 28 November 2016 event at Shrine Auditorium occurred.

## mammotab-netherlands

Convention: A table cell “Netherlands” links to the entity it denotes in its table: read the column header, the caption and the rest of the row to decide which of the same-named entities (for example a place, a sports team, a national team or a political party) the row means. When the table does not establish which one, the cell stays as it is.

- `mammotab:6X97D7BA:31:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table 6X97D7BA row 31 · caption: — · column: 'Country'] Country=Netherlands | City=Leiden | Name=Gandhiburg
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed Leiden location named Gandhiburg is situated.
- `mammotab:6X97D7BA:32:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table 6X97D7BA row 32 · caption: — · column: 'Country'] Country=Netherlands | City=Utrecht | Name=Gandhidreef
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed Utrecht location named Gandhidreef is situated.
- `mammotab:6X97D7BA:33:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table 6X97D7BA row 33 · caption: — · column: 'Country'] Country=Netherlands | City=Delft | Name=Gandhilaan
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed Delft location named Gandhilaan is situated.
- `mammotab:6X97D7BA:34:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table 6X97D7BA row 34 · caption: — · column: 'Country'] Country=Netherlands | City=Leiden | Name=Gandhistraat
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed Leiden location named Gandhistraat is situated.
- `mammotab:6X97D7BA:35:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table 6X97D7BA row 35 · caption: — · column: 'Country'] Country=Netherlands | City=Purmerend | Name=Mahatma Gandhistraat
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed Purmerend location named Mahatma Gandhistraat is situated.
- `mammotab:6X97D7BA:36:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table 6X97D7BA row 36 · caption: — · column: 'Country'] Country=Netherlands | City=Rotterdam | Name=Mahatma Gandhistraat
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed Rotterdam location named Mahatma Gandhistraat is situated.
- `mammotab:6X97D7BA:37:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table 6X97D7BA row 37 · caption: — · column: 'Country'] Country=Netherlands | City=Culemborg | Name=Gandhi
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed Culemborg location named Gandhi is situated.
- `mammotab:6X97D7BA:38:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table 6X97D7BA row 38 · caption: — · column: 'Country'] Country=Netherlands | City=Zaandam | Name=Gandhihof
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed Zaandam location named Gandhihof is situated.
- `mammotab:9AR80C74:31:1` **abstain_context_uncertain** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table 9AR80C74 row 31 · caption: — · column: 'Name of entity'] Name of entity=Nepal | Name of entity=Netherlands | Name of entity=New Zealand | Name of entity=Nicaragua
  - P2: uncertain / not_run  — The generic repeated “Name of entity” fields do not establish what kind of entity “Netherlands” denotes.
- `mammotab:9GAVCUPC:42:2` **abstain_context_uncertain** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table 9GAVCUPC row 42 · caption: — · column: 'North America Sources for tour dates in North America:\n*\n*\n*'] North America Sources for tour dates in North America:
*
*
*=February 13, 2018 | North America Sources for tour dates in North America:
*
*
*=Amsterdam | North America Sources for tour dates in North America:
*
*
*=Netherlands | North America Sources for tour dates in North America:
*
*
*=Melkweg
  - P2: uncertain / not_run  — In this tour-date row, “Netherlands” denotes the country containing the Amsterdam venue Melkweg.
- `mammotab:BP34NCMO:42:2` **abstain_context_uncertain** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table BP34NCMO row 42 · caption: — · column: 'Country'] Name=De Chocoladefabriek | Town/City=Amsterdam | Country=Netherlands
  - P2: uncertain / not_run  — “Netherlands” is the country of De Chocoladefabriek in Amsterdam.
- `mammotab:BP34NCMO:43:2` **abstain_context_uncertain** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table BP34NCMO row 43 · caption: — · column: 'Country'] Name=Cacaomuseum | Town/City=Amsterdam | Country=Netherlands
  - P2: uncertain / not_run  — “Netherlands” is the country of Cacaomuseum in Amsterdam.
- `mammotab:BP34NCMO:44:2` **abstain_context_uncertain** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table BP34NCMO row 44 · caption: — · column: 'Country'] Name=Gemeentemuseum Weesp | Town/City=Weesp | Country=Netherlands
  - P2: uncertain / not_run  — “Netherlands” is the country of Gemeentemuseum Weesp in Weesp.
- `mammotab:BP34NCMO:45:2` **abstain_context_uncertain** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table BP34NCMO row 45 · caption: — · column: 'Country'] Name=Nederlands Bakkerij Museum | Town/City=Hattem | Country=Netherlands
  - P2: uncertain / not_run  — “Netherlands” is the country of Nederlands Bakkerij Museum in Hattem.
- `mammotab:BXRZ0UVX:35:1` **abstain_context_uncertain** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table BXRZ0UVX row 35 · caption: — · column: 'Europe'] Europe=Rotterdam | Europe=Netherlands | Europe=Rotterdam Ahoy
  - P2: uncertain / not_run  — In this European location row, “Netherlands” denotes the country associated with Rotterdam and the Rotterdam Ahoy venue.
- `mammotab:C6WY8NSK:33:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table C6WY8NSK row 33 · caption: — · column: 'Country'] Country=Netherlands | Country=Netherlands | Blazon=Azure, billetty or, a lion with a coronet or armed and langued Gules holding in his dexter paw a sword Argent hilted or and in the sinister paw seven arrows Argent pointed and bound together or. | Article=Coat of arms of the Netherlands
  - P2: applies / selected Q55 — “Netherlands” denotes the country whose coat of arms and blazon are described by the row.
- `mammotab:C6WY8NSK:33:1` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table C6WY8NSK row 33 · caption: — · column: 'Country'] Country=Netherlands | Country=Netherlands | Blazon=Azure, billetty or, a lion with a coronet or armed and langued Gules holding in his dexter paw a sword Argent hilted or and in the sinister paw seven arrows Argent pointed and bound together or. | Article=Coat of arms of the Netherlands
  - P2: applies / selected Q55 — The cell denotes the country Netherlands, whose coat of arms is described in the row.
- `mammotab:CEQS3AIL:65:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table CEQS3AIL row 65 · caption: — · column: 'Country'] Country=Netherlands | NNA=Euroclear Netherlands NIEC
  - P2: applies / selected Q55 — The Country column identifies Netherlands as the country associated with the listed national numbering agency entry.
- `mammotab:CUHNYSVE:58:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table CUHNYSVE row 58 · caption: — · column: 'Country'] Country=Netherlands | City=Amsterdam | Airport=Amsterdam Airport Schiphol
  - P2: applies / selected Q55 — The cell denotes the country containing the Amsterdam and Amsterdam Airport Schiphol entry.
- `mammotab:DID22HKQ:12:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table DID22HKQ row 12 · caption: — · column: 'Country'] Date=7 December 2012 | City=Amsterdam | Country=Netherlands | Venue=Ziggo Dome
  - P2: applies / selected Q55 — The cell denotes the country for the Amsterdam venue entry dated 7 December 2012.
- `mammotab:DID22HKQ:14:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table DID22HKQ row 14 · caption: — · column: 'Country'] Date=12 December 2012 | City=Amsterdam | Country=Netherlands | Venue=Ziggo Dome
  - P2: applies / selected Q55 — The cell denotes the country for the Amsterdam venue entry dated 12 December 2012.
- `mammotab:DID22HKQ:15:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table DID22HKQ row 15 · caption: — · column: 'Country'] Date=13 December 2012 | City=Amsterdam | Country=Netherlands | Venue=Ziggo Dome
  - P2: applies / selected Q55 — The cell denotes the country for the Amsterdam venue entry dated 13 December 2012.
- `mammotab:DRKN0KQ7:0:1` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table DRKN0KQ7 row 0 · caption: — · column: 'Country'] Artist=Aernout Gerrit Mik | Country=Netherlands
  - P2: applies / selected Q55 — The Country column uses Netherlands as the country associated with artist Aernout Gerrit Mik.
- `mammotab:DRKN0KQ7:34:1` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table DRKN0KQ7 row 34 · caption: — · column: 'Country'] Artist=Marlene Dumas | Country=Netherlands
  - P2: applies / selected Q55 — The Country column uses Netherlands as the country associated with artist Marlene Dumas.
- `mammotab:FH0YN7Q4:34:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table FH0YN7Q4 row 34 · caption: — · column: 'Country'] Country=Netherlands | City=Amsterdam | Airport=Amsterdam Airport Schiphol
  - P2: applies / selected Q55 — The cell denotes the country Netherlands.
- `mammotab:FH0YN7Q4:35:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table FH0YN7Q4 row 35 · caption: — · column: 'Country'] Country=Netherlands | City=Rotterdam | Airport=Rotterdam The Hague Airport
  - P2: applies / selected Q55 — The cell denotes the country Netherlands.
- `mammotab:FNJRQ9DB:35:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table FNJRQ9DB row 35 · caption: List of concerts, showing date, city, country, venue, tickets sold, number of available tickets and amount of gross revenue · column: 'North America North America box score:\n* \n* \n* \n*'] North America North America box score:
* 
* 
* 
*=April 28, 2015 | North America North America box score:
* 
* 
* 
*=Amsterdam | North America North America box score:
* 
* 
* 
*=Netherlands | North America North America box score:
* 
* 
* 
*=Heineken Music Hall
  - P2: applies / selected Q55 — In this concert listing, Netherlands is the country associated with the Amsterdam concert.
- `mammotab:FNJRQ9DB:36:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table FNJRQ9DB row 36 · caption: List of concerts, showing date, city, country, venue, tickets sold, number of available tickets and amount of gross revenue · column: 'North America North America box score:\n* \n* \n* \n*'] North America North America box score:
* 
* 
* 
*=April 29, 2015 | North America North America box score:
* 
* 
* 
*=Amsterdam | North America North America box score:
* 
* 
* 
*=Netherlands | North America North America box score:
* 
* 
* 
*=Heineken Music Hall
  - P2: applies / selected Q55 — In this concert listing, Netherlands is the country associated with the Amsterdam concert.
- `mammotab:FXEKOESJ:41:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table FXEKOESJ row 41 · caption: — · column: 'Leg 1 - United Kingdom & Ireland'] Leg 1 - United Kingdom & Ireland=21 February 2023 | Leg 1 - United Kingdom & Ireland=Utrecht | Leg 1 - United Kingdom & Ireland=Netherlands | Leg 1 - United Kingdom & Ireland=TivoliVredenburg  (Ronda) | Leg 1 - United Kingdom & Ireland=Empress Of
  - P2: applies / selected Q55 — In this tour-date row, Netherlands denotes the country of the Utrecht venue rather than a team or organization.
- `mammotab:IBAJX44L:19:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table IBAJX44L row 19 · caption: — · column: 'Country'] Country=Netherlands | Division=North Holland | City=Amsterdam | Website=https://data.amsterdam.nl/ | Portal Solution=CKAN
  - P2: applies / selected Q55 — The cell denotes the country Netherlands in a geographic hierarchy containing North Holland and Amsterdam.
- `mammotab:LBQEXJWH:37:3` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table LBQEXJWH row 37 · caption: — · column: 'Country'] English Wikipedia entry name=National Library of the Netherlands | Identifier=NTA | Location=The Hague | Country=Netherlands
  - P2: applies / selected Q55 — The cell denotes the country Netherlands as the country location of the National Library of the Netherlands in The Hague.
- `mammotab:LBQEXJWH:9:3` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table LBQEXJWH row 9 · caption: — · column: 'Country'] English Wikipedia entry name=Biografisch Portaal | Identifier=BPN | Location=The Hague | Country=Netherlands
  - P2: applies / selected Q55 — The cell denotes the country Netherlands as the country location of Biografisch Portaal in The Hague.
- `mammotab:MFTOJ0HX:45:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table MFTOJ0HX row 45 · caption: — · column: 'Leg 1 - North America'] Leg 1 - North America=October 3, 2023 | Leg 1 - North America=Amsterdam | Leg 1 - North America=Netherlands | Leg 1 - North America=AFAS Live
  - P2: applies / selected Q55 — The country Netherlands, identified by the Amsterdam and AFAS Live tour-stop context.
- `mammotab:MPMW39DL:25:0` **does_not_apply_in_context** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table MPMW39DL row 25 · caption: — · column: 'Country-city'] Country-city=Netherlands | IATA=Netherlands | ICAO=Netherlands | Airport name=Netherlands | Notes=Netherlands
  - P2: does_not_apply / not_run  — The corrupted row repeats “Netherlands” in every field and does not establish a specific entity.
- `mammotab:MPMW39DL:25:1` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [table MPMW39DL row 25 · caption: — · column: 'IATA'] Country-city=Netherlands | IATA=Netherlands | ICAO=Netherlands | Airport name=Netherlands | Notes=Netherlands
  - P2: does_not_apply / not_run  — The value appears in an IATA field, but the corrupted row repeats “Netherlands” in every field and does not identify a specific entity or valid IATA code.
- `mammotab:MPMW39DL:25:2` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [table MPMW39DL row 25 · caption: — · column: 'ICAO'] Country-city=Netherlands | IATA=Netherlands | ICAO=Netherlands | Airport name=Netherlands | Notes=Netherlands
  - P2: does_not_apply / not_run  — The value appears in an ICAO field, but the corrupted row repeats “Netherlands” in every field and does not identify a specific entity or valid ICAO code.
- `mammotab:MPMW39DL:25:3` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [table MPMW39DL row 25 · caption: — · column: 'Airport name'] Country-city=Netherlands | IATA=Netherlands | ICAO=Netherlands | Airport name=Netherlands | Notes=Netherlands
  - P2: does_not_apply / not_run  — The value appears as an airport name, but the corrupted row supplies no information identifying a particular airport or other entity.
- `mammotab:MPMW39DL:25:4` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [table MPMW39DL row 25 · caption: — · column: 'Notes'] Country-city=Netherlands | IATA=Netherlands | ICAO=Netherlands | Airport name=Netherlands | Notes=Netherlands
  - P2: does_not_apply / not_run  — The notes value belongs to a corrupted row that repeats “Netherlands” across all fields and therefore does not establish a specific entity.
- `mammotab:MYUVPJUX:20:1` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table MYUVPJUX row 20 · caption: — · column: 'Country'] Satellite=NSS-9 | Country=Netherlands | Operator=SES World Skies | Type=Communications | Transponders=28 C-band | Rocket=Ariane 5 ECA | Status=Active
  - P2: applies / selected Q55 — The country Netherlands, given in the Country column for the NSS-9 communications satellite.
- `mammotab:NGTYR7JR:119:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table NGTYR7JR row 119 · caption: — · column: 'Country or territory'] Country or territory=Netherlands | President and year of visit=1989 George H. W. Bush 1989, 1991 Bill Clinton 1997 George W. Bush 2005 Barack Obama 2014
  - P2: applies / selected Q55 — The country or territory Netherlands in a table of presidential visits.
- `mammotab:O0KKTMVT:58:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table O0KKTMVT row 58 · caption: — · column: 'State'] Member=Thijs Reuten | Group (Party)=S&D (PvdA) | State=Netherlands
  - P2: applies / selected Q55 — The cell denotes the country/state Netherlands represented by the member in this political membership table.
- `mammotab:O0KKTMVT:66:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table O0KKTMVT row 66 · caption: — · column: 'State'] Member=Tineke Strik | Group (Party)=G/EFA (GL) | State=Netherlands
  - P2: applies / selected Q55 — The cell denotes the country/state Netherlands represented by the member in this political membership table.
- `mammotab:OHWD9IRM:45:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table OHWD9IRM row 45 · caption: List of concerts, showing date, city, country and venue · column: 'North America'] North America=April 15, 2018 | North America=Amsterdam | North America=Netherlands | North America=AFAS Live
  - P2: applies / selected Q55 — The caption identifies one field as a country, and Amsterdam and AFAS Live establish that Netherlands denotes the country on this concert row.
- `mammotab:PI2SZQZ1:13:4` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table PI2SZQZ1 row 13 · caption: — · column: 'Country'] Label=Silver | Distance=Marathon | Competition=Fortis Rotterdam Marathon | Venue=Rotterdam | Country=Netherlands
  - P2: applies / selected Q55 — The Country column and the Rotterdam competition and venue identify Netherlands as the country.
- `mammotab:PI2SZQZ1:35:4` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table PI2SZQZ1 row 35 · caption: — · column: 'Country'] Label=Silver | Distance=Marathon | Competition=Amsterdam Marathon | Venue=Amsterdam | Country=Netherlands
  - P2: applies / selected Q55 — The Country column and the Amsterdam competition and venue identify Netherlands as the country.
- `mammotab:QURX3O9B:42:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table QURX3O9B row 42 · caption: — · column: 'Country'] Country=Netherlands | City=Amsterdam | Airport=Amsterdam Airport Schiphol
  - P2: applies / selected Q55 — The Country column explicitly uses Netherlands for the country containing Amsterdam and Amsterdam Airport Schiphol.
- `mammotab:RQ5LMY86:24:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table RQ5LMY86 row 24 · caption: — · column: 'North America'] North America=June 12, 2015 | North America=Landgraaf | North America=Netherlands | North America=Pinkpop Festival
  - P2: applies / selected Q55 — Despite the repeated generic headers, the date, Landgraaf, and Pinkpop Festival context establishes Netherlands as the country in a concert or festival itinerary row.
- `mammotab:RZPSXHVW:14:2` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table RZPSXHVW row 14 · caption: — · column: 'Europe'] Europe=6 May 1984 | Europe=Rotterdam | Europe=Netherlands | Europe=Ahoy Hall
  - P2: applies / selected Q55 — Despite the repeated generic headers, the date, Rotterdam, and Ahoy Hall context establishes Netherlands as the country in an event itinerary row.
- `mammotab:SNOGJT7X:124:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table SNOGJT7X row 124 · caption: — · column: 'UN member state'] UN member state=Netherlands
  - P2: applies / selected Q55 — “Netherlands” denotes the country as a United Nations member state.
- `mammotab:VAYOZWQ6:46:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table VAYOZWQ6 row 46 · caption: — · column: 'Country'] Country=Netherlands | City=Amsterdam | Airport=Amsterdam Airport Schiphol
  - P2: applies / selected Q55 — “Netherlands” denotes the country containing Amsterdam and Amsterdam Airport Schiphol.
- `mammotab:YDJD2ZDJ:65:0` **proposed_repair** · baseline entity:Q55 (Netherlands) → entity:Q4310949 (Government of the Netherlands)
  - context: [table YDJD2ZDJ row 65 · caption: — · column: 'Government'] Government=Netherlands | Website=https://data.overheid.nl/
  - P2: applies / selected Q4310949 — “Netherlands” denotes the national government associated with the government-data website data.overheid.nl, rather than merely the country.
- `mammotab:YK6SQVDZ:31:0` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table YK6SQVDZ row 31 · caption: — · column: 'Country'] Country=Netherlands | City=Eindhoven | Airport=Eindhoven Airport
  - P2: applies / selected Q55 — “Netherlands” denotes the country containing Eindhoven and Eindhoven Airport.
- `mammotab:YQYY6QQZ:17:4` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table YQYY6QQZ row 17 · caption: — · column: 'Country'] Label=Silver | Distance=Marathon | Competition=Fortis Rotterdam Marathon | Venue=Rotterdam | Country=Netherlands
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed marathon event in Rotterdam took place.
- `mammotab:YQYY6QQZ:28:4` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table YQYY6QQZ row 28 · caption: — · column: 'Country'] Label=Silver | Distance=10K run | Competition=Tilburg Ladies Run | Venue=Tilburg | Country=Netherlands
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed 10K event in Tilburg took place.
- `mammotab:YQYY6QQZ:29:4` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table YQYY6QQZ row 29 · caption: — · column: 'Country'] Label=Silver | Distance=10 miles | Competition=Tilburg Ten Miles | Venue=Tilburg | Country=Netherlands
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed ten-mile event in Tilburg took place.
- `mammotab:YQYY6QQZ:30:4` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table YQYY6QQZ row 30 · caption: — · column: 'Country'] Label=Silver | Distance=Half marathon | Competition=Fortis Half Marathon Rotterdam | Venue=Rotterdam | Country=Netherlands
  - P2: applies / selected Q55 — The cell denotes the country Netherlands.
- `mammotab:YQYY6QQZ:38:4` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table YQYY6QQZ row 38 · caption: — · column: 'Country'] Label=Silver | Distance=Marathon | Competition=ING Amsterdam Marathon | Venue=Amsterdam | Country=Netherlands
  - P2: applies / selected Q55 — The cell denotes the country Netherlands.
- `mammotab:YQYY6QQZ:47:4` **retained_already_target** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table YQYY6QQZ row 47 · caption: — · column: 'Country'] Label=Silver | Distance=15K run | Competition=Fortis Zevenheuvelenloop | Venue=Nijmegen | Country=Netherlands
  - P2: applies / selected Q55 — The cell denotes the country Netherlands.
- `mammotab:YQYY6QQZ:9:4` **proposed_repair** · baseline nil: (None) → entity:Q55 (Netherlands)
  - context: [table YQYY6QQZ row 9 · caption: — · column: 'Country'] Label=Silver | Distance=Half marathon | Competition=Fortis City-Pier-City Run | Venue=The Hague | Country=Netherlands
  - P2: applies / selected Q55 — “Netherlands” denotes the country in which the listed half-marathon event in The Hague took place.
- `mammotab:ZXDVQ1TN:47:2` **does_not_apply_in_context** · baseline entity:Q55 (Netherlands) → None (None)
  - context: [table ZXDVQ1TN row 47 · caption: — · column: 'Canada, Leg #1   Support from Struc/tures and asightforsewneyes'] Canada, Leg #1   Support from Struc/tures and asightforsewneyes=Dordrecht | Canada, Leg #1   Support from Struc/tures and asightforsewneyes=Bibelot | Canada, Leg #1   Support from Struc/tures and asightforsewneyes=Netherlands
  - P2: does_not_apply / not_run  — The table does not establish what kind of entity “Netherlands” denotes.

## reddit-el-game

Convention: “game” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept game (Wikidata Q11410). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

- `reddit:comment:e47yl44:1` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: in madison wisconsin there's a classic arcade called 'geek mania', has tons of games and pinball machines. you pay $15 to get in and then all the games are free and you can stay as long as you want. we need to see more places like this. ] …Up in Spring there is a place called the [[Game]] Preserve. $15 but no bar. Even leave and come back later no re-charge. …
  - P2: applies / candidate_missing  — “Game” is part of the proper name “Game Preserve,” referring to a venue or organization in Spring.
- `reddit:comment:e4zpj2g:4` **proposed_repair** · baseline nil: (None) → entity:Q25220272 (roundnet)
  - context: [thread title: Crazy rally in a 'Spikeball' match, a sport that was featured on Shark Tank and gained popularity. ] …TIL Spikeball got kick started on The Shark. And that [[game]] is fun as hell. …
  - P2: applies / selected Q25220272 — “that game” refers back to Spikeball, described in the thread as a sport.
- `reddit:comment:e5oxo0m:2` **retained_already_target** · baseline entity:Q11410 (Game) → None (None)
  - context: [thread title: Cleveland Browns field goal attempt to get their first win in 2 years ] …The Browns are +5 in takeaways today. Since the Browns returned to the NFL, teams with a turnover margin of +5 or better in a [[game]] are 132-4-1. The Browns are responsible for two of those losses and the tie …
  - P2: applies / selected Q11410 — “a game” is used generically in a statistical statement about NFL games, not as the name of one particular match.
- `reddit:comment:egvhmuy:4` **does_not_apply_in_context** · baseline entity:Q11410 (Game) → None (None)
  - context: [thread title: Microsoft Corp said it has discovered hacking targeting democratic institutions, think tanks, and non-profit organizations in Europe. ] …Russia and China. They are using hacking as a way of undermining western democratic and civil society institutions. We are going to need to lift our [[game]] generally on security. Whatever evil they are planning, we shouldn't help them by letting them comb through our data. …
  - P2: does_not_apply / not_run  — “lift our game” is an idiom meaning to improve performance or capability, here regarding security; it does not denote a game entity.
- `reddit:comment:ejatfgy:0` **does_not_apply_in_context** · baseline entity:Q11410 (Game) → None (None)
  - context: [thread title: Ridley Scott's 'Alien' has spawned an academic industry that remains unsurpassed. No other film in history, not even 'The Godfather' or 'Psycho', has generated quite the amount of academic research, talks, and papers that 'Alien' has, from biology to post-humanism. ] …Used to play a [[game]] with my dad involving this movie. I was about 8 or so. I'd beg him to watch it. He'd tell me I'd get scared and turn it off again. I'd say no, I'm a big kid now. I don't get scared. He'd put the VHS in and I'd sit…
  - P2: does_not_apply / not_run  — The comment describes a private recurring activity between the speaker and their father rather than an identifiable game entity or the general concept in an abstract sense.
- `reddit:post:7p4vtu:2` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Tua Tagovailoa takes a horrible sack, then throws the game winning TD to win the ship for Alabama ] …Tua Tagovailoa takes a horrible sack, then throws the [[game]] winning TD to win the ship for Alabama …
  - P2: applies / candidate_missing  — In “game winning TD,” “game” denotes the particular Alabama championship match won by the touchdown described in the title.
- `reddit:post:81g5s8:2` **abstain_context_uncertain** · baseline entity:Q5520118 (Games pitched) → None (None)
  - context: [thread title: Sisters at the Phillies game ] …Sisters at the Phillies [[game]] …
  - P2: uncertain / not_run  — “the Phillies game” denotes a particular game involving the Philadelphia Phillies, but the supplied context gives no opponent, date, result, or other detail sufficient to establish which game.
- `reddit:post:8kf0m8:5` **abstain_no_candidate_selected** · baseline entity:Q5520118 (Games pitched) → None (None)
  - context: [thread title: Little kid makes an impressive catch during the Pittsburgh Pirates vs San Diego Padres game ] …Little kid makes an impressive catch during the Pittsburgh Pirates vs San Diego Padres [[game]] …
  - P2: applies / candidate_missing  — “game” denotes the particular baseball match between the Pittsburgh Pirates and San Diego Padres during which the described catch occurred.
- `reddit:post:8uj9jk:3` **abstain_context_uncertain** · baseline nil: (None) → None (None)
  - context: [thread title: Swedish captain asking how Germany’s game went ] …Swedish captain asking how Germany’s [[game]] went …
  - P2: uncertain / not_run  — Refers to a particular match involving Germany, but the available context does not identify the competition, opponent, date, or result sufficiently to establish which match.
- `reddit:post:a060qq:3` **abstain_no_candidate_selected** · baseline entity:Q508643 (Harvard–Yale football rivalry) → None (None)
  - context: [thread title: #22 Texas A&M defeats #7 LSU 74-72 in 7th overtime, winning the highest-scoring game in college football history ] …#22 Texas A&M defeats #7 LSU 74-72 in 7th overtime, winning the highest-scoring [[game]] in college football history …
  - P2: applies / candidate_missing  — Denotes the particular college-football game in which Texas A&M defeated LSU 74–72 after seven overtimes.
- `reddit:post:a4kwv9:4` **abstain_no_candidate_selected** · baseline entity:Q11410 (Game) → None (None)
  - context: [thread title: LeBron James surprises the assistant equipment manager for the Grizzles with his game worn shoes after the win in Memphis ] …LeBron James surprises the assistant equipment manager for the Grizzles with his [[game]] worn shoes after the win in Memphis …
  - P2: applies / candidate_missing  — In “game worn shoes,” the word identifies the particular basketball game in Memphis after which LeBron James gave away the shoes he had worn.
- `reddit:post:akvz16:3` **does_not_apply_in_context** · baseline entity:Q1610017 (Simulation video game) → None (None)
  - context: [thread title: Dear Ubisoft; Would you kindly please develop an Assassin’s Creed game set in Japan during the Feudal and/or Edo period(s). Sincerely; EVERYONE! ] …Dear Ubisoft; Would you kindly please develop an Assassin’s Creed [[game]] set in Japan during the Feudal and/or Edo period(s). Sincerely; EVERYONE! …
  - P2: does_not_apply / not_run  — Describes a requested, hypothetical Assassin’s Creed installment set in Japan rather than an established specific work or the general concept of games.

## reddit-el-him

Convention: The pronoun “him” links to the specific entity (a person, group, organization, thing or work) it refers to in the comment or its thread. When it refers to nothing specific (a dummy or generic use) or the referent cannot be established from the text, it stays unlinked.

- `reddit:comment:dsuk4fi:0` **abstain_no_candidate_selected** · baseline entity:Q11256 (Fidel Castro) → None (None)
  - context: [thread title: Trump administration bars Haitians from U.S. visas for low-skilled work ] …Good for [[him]]. I can't think of a better way to prove he's not a racist than to block the people he just insulted from entering the country. EDIT: This turned into a heated debate real quick about how Trump wasn't being…
  - P2: applies / candidate_missing  — “him” refers to Trump, whose administration’s action and alleged racism are being discussed.
- `reddit:comment:dtalzlh:12` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Trump Launched Campaign to Discredit Potential FBI Witnesses ] …pretty big news and fits in with other stories from the last couple weeks. The idea that Trump is now targeting specific FBI officials in very personal attacks is mind boggling. He's attempted to oust McCabe, to get [[him]] fired and used similar tactics on at least two others, according to this story. I wonder who else he has tried to pull under? It's almost like Trump is out to prove his own guilt. …
  - P2: applies / candidate_missing  — “him” refers anaphorically to McCabe, whom Trump allegedly attempted to have fired.
- `reddit:comment:dxh7o21:2` **proposed_repair** · baseline nil: (None) → entity:Q557730 (Sean Hannity)
  - context: [thread title: Megathread: Sean Hannity named as Michael Cohen's third client ] …I'm hoping he magically appears on the news somewhere tonight though I haven't been able to confirm that anybody intends to bring [[him]] in. …
  - P2: applies / selected Q557730 — In the thread context, “him” refers to Sean Hannity, the named subject whom the commenter hopes will appear on the news.
- `reddit:comment:dxuu8fc:2` **proposed_repair** · baseline nil: (None) → entity:Q23505 (George H. W. Bush)
  - context: [thread title: Report: President George H.W. Bush is in intensive care ] …He's still got one term in [[him]]. Carter/Bush 2020 …
  - P2: applies / selected Q23505 — “him” refers to President George H.W. Bush, jokingly described as still having another presidential term in him.
- `reddit:comment:dzifcj9:0` **proposed_repair** · baseline nil: (None) → entity:Q48337 (Morgan Freeman)
  - context: [thread title: Women accuse Morgan Freeman of inappropriate behavior, harassment ] …meh I've always found [[him]] over rated and a bit of a douchebag. this proves it …
  - P2: applies / selected Q48337 — “him” refers to Morgan Freeman, the named subject whom the commenter calls overrated.
- `reddit:comment:e6m19oa:6` **abstain_no_candidate_selected** · baseline entity:Q11256 (Fidel Castro) → None (None)
  - context: [thread title: Michael Moore’s “Fahrenheit 11/9” Aims Not at Trump But at Those Who Created the Conditions That Led to His Rise - Glenn Greenwald ] …for any one of the things Trump has been accused of and they quietly resign to "spend more time with family" or whatever safe reason they can muster. Trump doesn't care if you know he's a sack of crap or if you call [[him]] out for lying or flip flopping 24/7 and apparently, a decent portion of republicans don't care either. …
  - P2: applies / candidate_missing  — “him” refers to Trump, explicitly named immediately before the pronoun.
- `reddit:comment:e6syg8v:5` **abstain_context_uncertain** · baseline nil: (None) → None (None)
  - context: [thread title: Steve-O, Now 10 Years Sober, Just Crushed His First Triathlon ] …Steve-O is now sober, vegan and running triathlons, good for [[him]]. …
  - P2: uncertain / not_run  — “him” refers directly to Steve-O, who is described as sober, vegan, and running triathlons.
- `reddit:comment:ebfg1li:11` **proposed_repair** · baseline nil: (None) → entity:Q36159 (LeBron James)
  - context: [thread title: LeBron James surprises the assistant equipment manager for the Grizzles with his game worn shoes after the win in Memphis ] …she would wear Lebron shoes, and she was wearing a very exclusive shoe of his at the time. He asked her about her choice of shoes and she said she’s always been a Lebron fan. Very cool moment and a small gesture for [[him]] that clearly had a big impact on her. …
  - P2: applies / selected Q36159 — “him” refers to LeBron James, whose gift of game-worn shoes is characterized as a small gesture.
- `reddit:comment:eea5ao0:0` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [thread title: John Wick: Chapter 3 - Parabellum Official Trailer ] …Yuuup that's definitely [[him]]. Remember him from the old cheesy Double Dragon movie as well? So bad, but sooooo good. …
  - P2: does_not_apply / not_run  — “him” refers to a male person apparently recognized from the Double Dragon movie, but the supplied text does not establish his identity.
- `reddit:comment:eghwb8e:2` **proposed_repair** · baseline entity:Q4205822 (Him Law) → entity:Q166389 (Daniel Day-Lewis)
  - context: [thread title: ‘Aquaman’s Jason Momoa Joins Killer Cast Of Denis Villenueve’s ‘Dune’ ] …Daniel Day Lewis? I would cast [[him]] as the Guild Navigator just to see what he would do to prepare for the role. …
  - P2: applies / selected Q166389 — “him” refers anaphorically to Daniel Day-Lewis as the person the commenter would cast as the Guild Navigator.
- `reddit:comment:ej0zyay:2` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Christian Bale’s performance in The Prestige is fantastic the first time you watch it and unbelievably brilliant the 2nd time you watch it. (SPOILERS) ] …It's my favourite Nolan movie. I'd love for [[him]] to do something on a smaller scale like this again. Bale, Jackman, Serkis and Bowie all knocked it out of the park. They were fantastic. "Have you considered the cost of such a thing?" "Price is not an object" …
  - P2: applies / candidate_missing  — “him” refers to Nolan, whom the commenter wants to make another smaller-scale movie like The Prestige.
- `reddit:comment:epm1lo3:12` **proposed_repair** · baseline entity:Q11256 (Fidel Castro) → entity:Q22686 (Donald Trump)
  - context: [thread title: Navy official confirms White House requested USS McCain be kept away during Trump visit ] …President Snowflake doesn't understand why black kids don't want a Confederate memorial outside their school, but can't function while the name of a dead war hero that didn't like [[him]] appears in his line of sight. …
  - P2: applies / selected Q22686 — “him” refers to Trump, described sarcastically as “President Snowflake”; the dead war hero did not like Trump.

## reddit-el-history

Convention: “history” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept history (Wikidata Q309). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

- `reddit:comment:ds269m0:4` **abstain_no_candidate_selected** · baseline entity:Q309 (History) → None (None)
  - context: [thread title: Man cleared of rape after Facebook message proves his innocence ] …readng between the lines, what happened is that the cops used the womans facebook conversation [[history]] as evidence. she had edited it, deleting certain messages to change the context of what was said to make it look like he was apologizing for raping her. what he was apologizing for was ignoring her... the sister in…
  - P2: applies / candidate_missing  — “history” means the stored or documented record of the woman’s Facebook conversation, which police used as evidence.
- `reddit:comment:dssdis9:3` **proposed_repair** · baseline entity:Q131110 (History of the United States) → entity:Q309 (history)
  - context: [thread title: Report: Porn star said she had yearlong affair with Trump in 2006 ] …donald trump has had more scandals than any president in [[history]] and it’s year 1. I can’t wait to see how thick the file is when it’s all finished. I don’t know if this country will ever see such a monumental fuckup of a president ever again …
  - P2: applies / selected Q309 — The phrase “any president in history” invokes history broadly as the general historical record, rather than the past of one explicitly scoped entity.
- `reddit:comment:dynbghx:1` **does_not_apply_in_context** · baseline entity:Q131110 (History of the United States) → None (None)
  - context: [thread title: Trump Tells Macron the U.S. Will Withdraw From Iran Nuclear Deal ] …The next president is going to make their mark on [[history]], if nothing else, just by cleaning up the messes that Trump made. …
  - P2: does_not_apply / not_run  — “history” is part of the conventional expression “make their mark on history,” which the annotation convention explicitly treats as a nonreferential idiom.
- `reddit:comment:envdwzi:2` **proposed_repair** · baseline entity:Q131110 (History of the United States) → entity:Q865 (Taiwan)
  - context: [thread title: Taiwan legalises same-sex marriage ] …This is truly a milestone in my country's [[history]]. And it's worth mentioning that today is also the International Day Against Homophobia, Transphobia and Biphobia. I'm fuckin' proud to be Taiwanese! …
  - P2: applies / selected Q865 — “my country’s history” means the past of Taiwan; the writer identifies the country by saying they are Taiwanese.
- `reddit:comment:eovo453:4` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Hong Kong protestors demand China be held to account for 1989 Tiananmen crackdown ] …China and Japan are the most uh, controversial ones. That deny their own [[history]]. …
  - P2: applies / candidate_missing  — “their own history” refers collectively to the respective pasts or historical records of China and Japan.
- `reddit:post:7wyw8d:3` **retained_already_target** · baseline entity:Q309 (History) → None (None)
  - context: [thread title: ELI5: Why don’t we ever hear about common medical conditions (like asthma or diabetes) when reading about history? Are these modem maladies or did they just have different names? ] …ELI5: Why don’t we ever hear about common medical conditions (like asthma or diabetes) when reading about [[history]]? Are these modem maladies or did they just have different names? …
  - P2: applies / selected Q309 — “reading about history” uses history broadly, referring to the general study or record of the past.
- `reddit:post:8518cm:1` **abstain_no_candidate_selected** · baseline entity:Q131110 (History of the United States) → None (None)
  - context: [thread title: For the first time in NCAA tournament history a 16 seed has beat a 1 seed. UMBC (16) beats Virginia (1) 74 to 54 ] …For the first time in NCAA tournament [[history]] a 16 seed has beat a 1 seed. UMBC (16) beats Virginia (1) 74 to 54 …
  - P2: applies / candidate_missing  — “NCAA tournament history” means the historical record of the NCAA tournament.
- `reddit:post:a060qq:5` **proposed_repair** · baseline nil: (None) → entity:Q1109032 (college football)
  - context: [thread title: #22 Texas A&M defeats #7 LSU 74-72 in 7th overtime, winning the highest-scoring game in college football history ] …#22 Texas A&M defeats #7 LSU 74-72 in 7th overtime, winning the highest-scoring game in college football [[history]] …
  - P2: applies / selected Q1109032 — “college football history” means the historical record of the sport or field of college football.
- `reddit:post:a9v9st:9` **retained_already_target** · baseline entity:Q309 (History) → None (None)
  - context: [thread title: Elon Musk: "We know we’ll run out of dead dinosaurs to mine for fuel & have to use sustainable energy eventually, so why not go renewable now & avoid increasing risk of climate catastrophe? Betting that science is wrong & oil companies are right is the dumbest experiment in history by far." ] …for fuel & have to use sustainable energy eventually, so why not go renewable now & avoid increasing risk of climate catastrophe? Betting that science is wrong & oil companies are right is the dumbest experiment in [[history]] by far." …
  - P2: applies / selected Q309 — “In history” means across historical time or the general historical record, not the history of a specific entity.
- `reddit:post:b1k11o:6` **proposed_repair** · baseline entity:Q961603 (Jewish history) → entity:Q309 (history)
  - context: [thread title: In solidarity with Muslims, New Zealand Jewish community shut synagogues on Shabbat for first time in history ] …In solidarity with Muslims, New Zealand Jewish community shut synagogues on Shabbat for first time in [[history]] …
  - P2: applies / selected Q309 — “For first time in history” refers broadly to historical time. The wording does not explicitly scope history to Jewish history or to a particular organization.
- `reddit:post:b52864:6` **retained_already_target** · baseline entity:Q309 (History) → None (None)
  - context: [thread title: Ridley Scott's 'Alien' has spawned an academic industry that remains unsurpassed. No other film in history, not even 'The Godfather' or 'Psycho', has generated quite the amount of academic research, talks, and papers that 'Alien' has, from biology to post-humanism. ] …Ridley Scott's 'Alien' has spawned an academic industry that remains unsurpassed. No other film in [[history]], not even 'The Godfather' or 'Psycho', has generated quite the amount of academic research, talks, and papers that 'Alien' has, from biology to post-humanism. …
  - P2: applies / selected Q309 — “No other film in history” compares films across the general historical record rather than referring to the history of one particular film.
- `reddit:post:c2v3an:2` **retained_already_target** · baseline entity:Q309 (History) → None (None)
  - context: [thread title: Alexandria Ocasio-Cortez Defends Concentration Camp Comments: ‘History Will Be Kind to Those Who Stood Up to This Injustice’ ] …Alexandria Ocasio-Cortez Defends Concentration Camp Comments: ‘[[History]] Will Be Kind to Those Who Stood Up to This Injustice’ …
  - P2: applies / selected Q309 — “History” is personified as judging how people responded to an injustice, but it still denotes the general historical record or posterity’s historical judgment.

## reddit-el-it

Convention: The pronoun “it” links to the specific entity (a person, group, organization, thing or work) it refers to in the comment or its thread. When it refers to nothing specific (a dummy or generic use) or the referent cannot be established from the text, it stays unlinked.

- `reddit:comment:dth2qc8:0` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: ELI5: When you shoot a gun up into the air, does the bullet fall down with a force strong enough to kill? ] …Short answer, if [[it]]'s fired perfectly straight up, it will tumble end over end on the way down and probably won't do any damage. If it's not perfectly straight, it will travel in an arc and can still be at lethal speeds when it comes…
  - P2: applies / candidate_missing  — The pronoun refers to the bullet shot upward in the scenario posed by the thread.
- `reddit:comment:dth2qc8:16` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: ELI5: When you shoot a gun up into the air, does the bullet fall down with a force strong enough to kill? ] …If it's not perfectly straight, it will travel in an arc and can still be at lethal speeds when it comes down. A couple years ago a 12 year old died on the Fourth of July because a neighbor fired a gun in the air and [[it]] came down into the boy's head. …
  - P2: applies / candidate_missing  — The pronoun refers to the projectile fired into the air by the neighbor, which subsequently struck the boy.
- `reddit:comment:dth2qc8:2` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: ELI5: When you shoot a gun up into the air, does the bullet fall down with a force strong enough to kill? ] …Short answer, if it's fired perfectly straight up, [[it]] will tumble end over end on the way down and probably won't do any damage. If it's not perfectly straight, it will travel in an arc and can still be at lethal speeds when it comes down. A couple years ago a 12 year old…
  - P2: applies / candidate_missing  — The pronoun refers to the bullet fired perfectly straight upward.
- `reddit:comment:dth2qc8:4` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: ELI5: When you shoot a gun up into the air, does the bullet fall down with a force strong enough to kill? ] …Short answer, if it's fired perfectly straight up, it will tumble end over end on the way down and probably won't do any damage. If [[it]]'s not perfectly straight, it will travel in an arc and can still be at lethal speeds when it comes down. A couple years ago a 12 year old died on the Fourth of July because a neighbor fired a gun in the air and it came…
  - P2: applies / candidate_missing  — The pronoun refers to the bullet, under the alternative condition that its trajectory is not perfectly vertical.
- `reddit:comment:dth2qc8:5` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: ELI5: When you shoot a gun up into the air, does the bullet fall down with a force strong enough to kill? ] …Short answer, if it's fired perfectly straight up, it will tumble end over end on the way down and probably won't do any damage. If it's not perfectly straight, [[it]] will travel in an arc and can still be at lethal speeds when it comes down. A couple years ago a 12 year old died on the Fourth of July because a neighbor fired a gun in the air and it came down into the boy's head. …
  - P2: applies / candidate_missing  — The pronoun refers to the bullet traveling along a nonvertical arc.
- `reddit:comment:dth2qc8:9` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: ELI5: When you shoot a gun up into the air, does the bullet fall down with a force strong enough to kill? ] …answer, if it's fired perfectly straight up, it will tumble end over end on the way down and probably won't do any damage. If it's not perfectly straight, it will travel in an arc and can still be at lethal speeds when [[it]] comes down. A couple years ago a 12 year old died on the Fourth of July because a neighbor fired a gun in the air and it came down into the boy's head. …
  - P2: applies / candidate_missing  — The pronoun refers to the bullet as it descends after traveling in an arc.
- `reddit:comment:dug48iq:4` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [thread title: ELI5: Why is it so much more common to see people in Asian countries wearing masks during a virus outbreak as opposed to America? ] …Here in Korea, we have atleast 2 outbreaks each year. Because people started to wear masks so often, [[it]]s basically fashionalbe to wear it now. I think the pollution from china also has a play in this phenomenon. …
  - P2: does_not_apply / not_run  — This is a dummy use in the construction “it's basically fashionable to wear it,” not a pronoun denoting a specific entity.
- `reddit:comment:dxiflsq:3` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [thread title: Bernie Sanders introduces bill to impose jail time for execs behind opioid crisis ] …Just to be clear, you can't retroactively imprison people for breaking a law before [[it]] was passed. But this may help stop the predatory practices from continuing. …
  - P2: does_not_apply / not_run  — The pronoun is bound to the generic indefinite phrase “a law” in a general claim about retroactive imprisonment, rather than denoting one textually established specific law.
- `reddit:comment:dxv31yh:0` **abstain_context_uncertain** · baseline nil: (None) → None (None)
  - context: [thread title: Newly discovered Amazon reef is six times bigger than previously thought, and it extends into oil drilling concessions. Researchers are now calling on the oil company to cancel its drilling project ] …Yeah [[it]] seems crazy. It's not like some deep trench in the middle of nowhere ocean. It's off the mouth of the largest river in the world and off the coast of the largest country on the continent. > Unprecedented…
  - P2: uncertain / not_run  — “It” refers broadly to something about the situation described in the title, but the text does not establish whether the intended referent is the Amazon reef, its location, or the proposed drilling project.
- `reddit:comment:dxv31yh:2` **proposed_repair** · baseline nil: (None) → entity:Q23905739 (Amazon Reef)
  - context: [thread title: Newly discovered Amazon reef is six times bigger than previously thought, and it extends into oil drilling concessions. Researchers are now calling on the oil company to cancel its drilling project ] …Yeah it seems crazy. [[It]]'s not like some deep trench in the middle of nowhere ocean. It's off the mouth of the largest river in the world and off the coast of the largest country on the continent. > Unprecedented submersible video surveys…
  - P2: applies / selected Q23905739 — “It” refers to the newly discovered Amazon reef, which the following sentences distinguish from a remote deep-ocean trench and locate near the Amazon River and Brazil.
- `reddit:comment:dy1x6l9:1` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Puerto Rico opens bid for statehood, enlists 5.6 million islanders in US ] …The GOP will fight [[it]] to the death. They don't want two more Democratic senators. Especially two brown ones. …
  - P2: applies / candidate_missing  — “It” refers to Puerto Rico's bid for U.S. statehood.
- `reddit:comment:eixe15g:3` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: America’s system of tipping at restaurants defies all economic logic ] …What to me is weird is more the tipping culture that [[it]] has created. You are expected to tip for anything this days! :/ …
  - P2: applies / candidate_missing  — “It” refers to America's restaurant-tipping system, which the commenter says created the broader tipping culture.
- `reddit:comment:emuauks:0` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [thread title: Schiff Introduces Constitutional Amendment to Overturn Citizens United ] …This is the prerequis[[it]]e to returning American to a basic level of sanity. Until we can actually regulate the money in politics, it will continue to rule politics. …
  - P2: does_not_apply / not_run  — The letters “it” occur inside the word “prerequisite”; this is not a pronoun.
- `reddit:post:7qdvn9:2` **proposed_repair** · baseline entity:Q11661 (Information technology) → entity:Q9128 (light)
  - context: [thread title: ELI5: If light moves at a constant speed, does it never need to speed up? How can it be instantly at 300,000km/s? ] …ELI5: If light moves at a constant speed, does [[it]] never need to speed up? How can it be instantly at 300,000km/s? …
  - P2: applies / selected Q9128 — “It” refers to light.
- `reddit:post:7t0pu5:4` **proposed_repair** · baseline nil: (None) → entity:Q12888135 (candle)
  - context: [thread title: ELI5: Why does a candle not create smoke when burning but lots of smoke when you blow it out? ] …ELI5: Why does a candle not create smoke when burning but lots of smoke when you blow [[it]] out? …
  - P2: applies / selected Q12888135 — “It” refers to the candle that is blown out.
- `reddit:post:8mhtme:3` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Lack of paid sick leave increases poverty. It also increases medical care costs and use of welfare. ] …Lack of paid sick leave increases poverty. [[It]] also increases medical care costs and use of welfare. …
  - P2: applies / candidate_missing  — “It” refers to the lack of paid sick leave, which is said to increase poverty, medical-care costs, and welfare use.
- `reddit:post:b3myct:3` **abstain_no_candidate_selected** · baseline entity:Q6091497 (It (Phish video)) → None (None)
  - context: [thread title: Christian Bale’s performance in The Prestige is fantastic the first time you watch it and unbelievably brilliant the 2nd time you watch it. (SPOILERS) ] …Christian Bale’s performance in The Prestige is fantastic the first time you watch [[it]] and unbelievably brilliant the 2nd time you watch it. (SPOILERS) …
  - P2: applies / candidate_missing  — The pronoun refers to the film The Prestige, whose repeated viewing reveals the quality of Christian Bale’s performance.
- `reddit:post:b3myct:5` **abstain_no_candidate_selected** · baseline entity:Q6091497 (It (Phish video)) → None (None)
  - context: [thread title: Christian Bale’s performance in The Prestige is fantastic the first time you watch it and unbelievably brilliant the 2nd time you watch it. (SPOILERS) ] …Christian Bale’s performance in The Prestige is fantastic the first time you watch it and unbelievably brilliant the 2nd time you watch [[it]]. (SPOILERS) …
  - P2: applies / candidate_missing  — The pronoun refers to the film The Prestige on a second viewing.

## reddit-el-life

Convention: “life” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept life (Wikidata Q3). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

- `reddit:comment:dth8ass:3` **does_not_apply_in_context** · baseline entity:Q2867027 (Personal life) → None (None)
  - context: [thread title: The First Purge - Official Poster ] …Holy shit I've never wished for anything harder in my [[life]]. …
  - P2: does_not_apply / not_run  — The phrase “never wished for anything harder in my life” is an idiomatic time expression meaning roughly “never ever,” rather than a reference to life as an entity or concept.
- `reddit:comment:duapk27:10` **retained_already_target** · baseline entity:Q3 (Life) → None (None)
  - context: [thread title: Aaron Feis, an assistant football coach at Marjory Stoneman Douglas High School, died a hero yesterday as he saved countless students by shielding them from the shooter. ] …He was one of my high school football coaches. A great man always stressed day in and day out to DO YOUR JOB. This man died doing his job, as he was also a school security guard, giving his [[life]] for the safety of the students …
  - P2: applies / selected Q3 — “Giving his life” means dying or sacrificing his existence to protect students, so it refers to life in the general sense.
- `reddit:comment:dvh0xor:3` **abstain_context_uncertain** · baseline entity:Q3557866 (Life (video games)) → None (None)
  - context: [thread title: 80 percent of mass shooters showed no interest in video games, researcher says ] …This is the answer right here. When video games rule your [[life]], ain't no time for you to go out and buy a gun then shoot up the neighborhood. The most harm a gamer will do is threaten to fuck yer mum. And swatting. …
  - P2: uncertain / not_run  — “Rule your life” means dominate a person's overall lived experience, activities, or circumstances. It does not name the video game Life.
- `reddit:comment:dwr5hox:13` **abstain_context_uncertain** · baseline nil: (None) → None (None)
  - context: [thread title: Possible active shooter at Youtube in San Bruno ] …and that's what I responded to. I had no idea that this was going to be the top comment and didn't mean to give bad information inadvertently. The chief confirmed the shooter wounded 3 people before taking her own [[life]]. …
  - P2: uncertain / not_run  — “Taking her own life” means causing her own death, so “life” refers to life in the general sense.
- `reddit:comment:ehdq3sq:0` **retained_already_target** · baseline entity:Q3 (Life) → None (None)
  - context: [thread title: Pakistan shoots down two Indian aircraft inside Pakistani airspace; one pilot arrested ] …I mean in terms of the potential loss of [[life]] on both sides it might actually help humanity stave off global warming and starvation in the future. Not to be an asshole but ghengis khan killed enough people to cause a mini ice age. …
  - P2: applies / selected Q3 — “Potential loss of life on both sides” refers generally to people dying in the conflict.
- `reddit:post:7ylx3m:4` **proposed_repair** · baseline entity:Q2867027 (Personal life) → entity:Q3 (life)
  - context: [thread title: People with more wealth tend to report being happier with life, according to a new psychological study of more than 4,000 millionaires. The study also found evidence that millionaires who earned their wealth were happier than those who inherited it. ] …People with more wealth tend to report being happier with [[life]], according to a new psychological study of more than 4,000 millionaires. The study also found evidence that millionaires who earned their wealth were happier than those who inherited it. …
  - P2: applies / selected Q3 — Being “happier with life” concerns satisfaction with one's overall lived experience and circumstances, referring to life in the general sense.
- `reddit:post:826s5x:2` **proposed_repair** · baseline nil: (None) → entity:Q3 (life)
  - context: [thread title: The Role of Luck in Life Success Is Far Greater Than We Realized ] …The Role of Luck in [[Life]] Success Is Far Greater Than We Realized …
  - P2: applies / selected Q3 — “Life Success” means success achieved across a person's life or lived experience; it does not identify a particular named work or organization.
- `reddit:post:87icrb:8` **proposed_repair** · baseline nil: (None) → entity:Q3 (life)
  - context: [thread title: Former New York Giants linebacker and Montana State star Corey Widmer has declined his nomination to the Montana Football Hall of Fame, saying the sport ''destroyed my life.'' ] …Former New York Giants linebacker and Montana State star Corey Widmer has declined his nomination to the Montana Football Hall of Fame, saying the sport ''destroyed my [[life]].'' …
  - P2: applies / selected Q3 — “Destroyed my life” means severely damaged Corey Widmer's overall lived experience, happiness, or circumstances, so it refers to life generally.
- `reddit:post:8vofqg:1` **proposed_repair** · baseline entity:Q2867027 (Personal life) → entity:Q3 (life)
  - context: [thread title: Man’s life ‘destroyed’ following classmate’s false rape allegation ] …Man’s [[life]] ‘destroyed’ following classmate’s false rape allegation …
  - P2: applies / selected Q3 — The man's life as a whole—his lived experience and personal circumstances—was allegedly ruined by the false accusation. This is a general sense of life, not the name of a specific entity or merely an idiom.

## reddit-el-love

Convention: “love” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept love (Wikidata Q316). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

- `reddit:comment:ds2vl47:0` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Good movie, bad physics. ] …I absolutely [[love]] the MCU movies, but Spider-Man said it best in Civil War when he saw Cap throwing his shield and said, "That thing doesn't obey the laws of physics at all." …
  - P2: applies / candidate_missing  — The verb expresses affection for the MCU movies, not love as a general concept.
- `reddit:comment:dtkrwgv:0` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Pelosi Sends Letter to Speaker Ryan Calling for Removal of Chairman Nunes and End to House Republicans’ Partisan Charade ] …I [[love]] this move. It makes ryan explicitly chose to be complicit in the event that this move blows up in the R's faces, which it inevitably will. …
  - P2: applies / candidate_missing  — The object of affection is “this move,” recoverable as Pelosi's action described by the post title.
- `reddit:comment:dujxwdc:1` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Doug Jones says arming teachers is “the dumbest idea I’ve ever heard” ] …I fucking [[love]] that he crushed Roy Moore. Great job, Alabama. Edit: I don't care what your definition of "crushed" is. Alabama chose a good man over a pedophile. Deal with it. …
  - P2: applies / candidate_missing  — The occurrence takes a clause as its object: the commenter is pleased that Doug Jones defeated Roy Moore.
- `reddit:comment:dun46i2:2` **abstain_no_candidate_selected** · baseline entity:Q316 (Love) → None (None)
  - context: [thread title: USA Beats Canada for Womens Hockey Gold Medal in Pyeongchang ] …I stayed up until 2:00 AM and my heart hurts, and I [[love]] it. …
  - P2: applies / candidate_missing  — The pronoun “it” refers to the game outcome or gold-medal victory identified by the post title.
- `reddit:comment:e15uj5e:0` **proposed_repair** · baseline nil: (None) → entity:Q313316 (Romelu Lukaku)
  - context: [thread title: Lukaku shows that not all soccer players are floppers ] …[[Love]] Lukaku , his passion and drive can infect a dressing room and he's all about the team He's been United best asset this year imo can't wait to see what this Belgium squad can do in the tourney …
  - P2: applies / selected Q313316 — The occurrence directly expresses affection for Lukaku.
- `reddit:comment:eahb91n:3` **abstain_no_candidate_selected** · baseline entity:Q316 (Love) → None (None)
  - context: [thread title: The Minnesota Vikings follow up a touchdown with a limbo celebration ] …What’s up with them backing off the celebration penalties lately ? I [[love]] it. …
  - P2: applies / candidate_missing  — The pronoun “it” refers to the practice of backing off celebration penalties, rather than to love generally.
- `reddit:post:7pxqgu:0` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: We Love To Be Represented ] …We [[Love]] To Be Represented …
  - P2: applies / candidate_missing  — The infinitive phrase supplies the object: the speaker values the state of being represented.
- `reddit:post:7vrnwh:2` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Tennessee sheriff taped saying 'I love this shit' after ordering suspect's killing ] …Tennessee sheriff taped saying 'I [[love]] this shit' after ordering suspect's killing …
  - P2: applies / candidate_missing  — “This shit” contextually points to the conduct involving the ordered killing, so the occurrence does not denote love in general.
- `reddit:post:a9b94q:9` **retained_already_target** · baseline entity:Q316 (Love) → None (None)
  - context: [thread title: Pope slams 'insatiable greed' at Christmas Eve Mass: Pope Francis has reminded Christians that their messiah was born in poverty and said they should focus on love and charity instead of "consumerism." 10,000 people attended the event in St. Peter's Basilica. ] …Pope slams 'insatiable greed' at Christmas Eve Mass: Pope Francis has reminded Christians that their messiah was born in poverty and said they should focus on [[love]] and charity instead of "consumerism." 10,000 people attended the event in St. Peter's Basilica. …
  - P2: applies / selected Q316 — “Love” denotes the general moral or emotional concept, coordinated with charity and contrasted with consumerism, rather than a specific object of affection.

## reddit-el-man

Convention: “man” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept man (Wikidata Q8441). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

- `reddit:comment:dsekfbn:0` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [thread title: (ELI5) Why is it when you wake up from a nightmare sometimes you still have an overwhelming sense dread? ] …[[man]] I hate when I have to run away from a tiger …
  - P2: does_not_apply / not_run  — An interjection expressing frustration or emphasis, not a reference to a male person.
- `reddit:comment:duapk27:4` **proposed_repair** · baseline nil: (None) → entity:Q133897676 (Aaron Feis)
  - context: [thread title: Aaron Feis, an assistant football coach at Marjory Stoneman Douglas High School, died a hero yesterday as he saved countless students by shielding them from the shooter. ] …He was one of my high school football coaches. A great [[man]] always stressed day in and day out to DO YOUR JOB. This man died doing his job, as he was also a school security guard, giving his life for the safety of the students …
  - P2: applies / selected Q133897676 — “A great man” describes the specific coach discussed in the title and comment, Aaron Feis.
- `reddit:comment:duapk27:7` **proposed_repair** · baseline nil: (None) → entity:Q133897676 (Aaron Feis)
  - context: [thread title: Aaron Feis, an assistant football coach at Marjory Stoneman Douglas High School, died a hero yesterday as he saved countless students by shielding them from the shooter. ] …He was one of my high school football coaches. A great man always stressed day in and day out to DO YOUR JOB. This [[man]] died doing his job, as he was also a school security guard, giving his life for the safety of the students …
  - P2: applies / selected Q133897676 — “This man” refers back to the specific coach identified by the title as Aaron Feis.
- `reddit:comment:dujxwdc:15` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Doug Jones says arming teachers is “the dumbest idea I’ve ever heard” ] …I fucking love that he crushed Roy Moore. Great job, Alabama. Edit: I don't care what your definition of "crushed" is. Alabama chose a good [[man]] over a pedophile. Deal with it. …
  - P2: applies / candidate_missing  — The “good man” chosen by Alabama refers to Doug Jones, who is named in the post title and contrasted with Roy Moore.
- `reddit:comment:duq0z30:0` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [thread title: Official Discussion: Annihilation [SPOILERS] ] …[[Man]], you ain't kidding. I want to use it in an RPG this weekend. Like, before anyone gets the reference because it was soooooo good. …
  - P2: does_not_apply / not_run  — A conversational interjection or form of address in “Man, you ain't kidding,” rather than a reference to an entity.
- `reddit:comment:dv0idug:2` **proposed_repair** · baseline nil: (None) → entity:Q928064 (Wesley Johnson)
  - context: [thread title: James Harden drops Wesley Johnson and hits the 3 ] …That silent introspection when you have just murdered a [[man]]. …
  - P2: applies / selected Q928064 — In the hyperbolic joke about having “murdered a man,” the man is Wesley Johnson, whom the title says James Harden dropped before making a three-point shot.
- `reddit:comment:e5ocpag:1` **proposed_repair** · baseline nil: (None) → entity:Q8441 (man)
  - context: [thread title: Serena Williams fined $17,000 for three violations in US Open final loss ] …Imagine if a [[man]] had said that, like Federer says, "I could not have cheated, I have 4 kids. They're twins!". …
  - P2: applies / selected Q8441 — A hypothetical, generic male person contrasted with Serena Williams, not a particular established individual; Federer is only offered as an example of what such a man might say.
- `reddit:post:7ni6op:0` **abstain_context_uncertain** · baseline nil: (None) → None (None)
  - context: [thread title: Man cleared of rape after Facebook message proves his innocence ] …[[Man]] cleared of rape after Facebook message proves his innocence …
  - P2: uncertain / not_run  — The headline refers to a particular man who was cleared of rape after a Facebook message supported his innocence, but it does not identify him by name.
- `reddit:post:7svcim:0` **proposed_repair** · baseline entity:Q5 (Human) → entity:Q8441 (man)
  - context: [thread title: The smarter the man, the better for your relationship, says new research. Intelligence in male individuals predicts both likelihood to get married and likelihood to stay married. The results suggest intelligence to be an evolutionary fitness indicator in mating. ] …The smarter the [[man]], the better for your relationship, says new research. Intelligence in male individuals predicts both likelihood to get married and likelihood to stay married. The results suggest intelligence to be an evolutionary…
  - P2: applies / selected Q8441 — Generic use referring to men generally, not to a particular individual.
- `reddit:post:8gyakx:0` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [thread title: Man ‘trying to take selfie' with bear gets mauled to death ] …[[Man]] ‘trying to take selfie' with bear gets mauled to death …
  - P2: does_not_apply / not_run  — An unnamed specific man involved in the reported bear-selfie incident, but his identity is not established by the supplied context.
- `reddit:post:8vofqg:0` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [thread title: Man’s life ‘destroyed’ following classmate’s false rape allegation ] …[[Man]]’s life ‘destroyed’ following classmate’s false rape allegation …
  - P2: does_not_apply / not_run  — An unnamed specific man whose life was reportedly destroyed following a classmate’s false rape allegation, but his identity is not established by the supplied context.
- `reddit:post:auscbe:1` **proposed_repair** · baseline nil: (None) → entity:Q434118 (George Pell)
  - context: [thread title: Cardinal George Pell, once the third most powerful man in the Vatican and Australia’s most senior Catholic, has been found guilty of child sexual abuse after a trial in Melbourne. ] …Cardinal George Pell, once the third most powerful [[man]] in the Vatican and Australia’s most senior Catholic, has been found guilty of child sexual abuse after a trial in Melbourne. …
  - P2: applies / selected Q434118 — A descriptive reference to the specifically named person Cardinal George Pell.

## reddit-el-movie

Convention: “movie” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept film (Wikidata Q11424). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

- `reddit:comment:ds2vvd5:3` **abstain_context_uncertain** · baseline nil: (None) → None (None)
  - context: [thread title: Good movie, bad physics. ] …some reason. It just looks so cool. I sometimes just pretend that it's had high tech modifications made to it so that it can basically fly back whenever. He sort of had that in Age of Ultron but didn't in any other [[movie]]. …
  - P2: uncertain / not_run  — “Any other movie” quantifies generically over films rather than identifying one particular work.
- `reddit:comment:dsf55rn:2` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: It is 4 months until Solo: A Star Wars Story is released and there hasn’t been any promotional material for it at all. ] …It's also not normal to have a Star Wars [[movie]] coming out 6 months after a Star Wars movie. They are intentionally keeping the mindshare for these films separate. …
  - P2: applies / candidate_missing  — The first “Star Wars movie” is the upcoming film discussed by the thread, Solo: A Star Wars Story.
- `reddit:comment:dsf55rn:5` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: It is 4 months until Solo: A Star Wars Story is released and there hasn’t been any promotional material for it at all. ] …It's also not normal to have a Star Wars movie coming out 6 months after a Star Wars [[movie]]. They are intentionally keeping the mindshare for these films separate. …
  - P2: applies / candidate_missing  — The second “Star Wars movie” denotes the earlier Star Wars film released roughly six months before Solo: A Star Wars Story, namely Star Wars: The Last Jedi.
- `reddit:comment:dt5tzy8:1` **proposed_repair** · baseline entity:Q573998 (/Film) → entity:Q11424 (film)
  - context: [thread title: Blockbuster films ignore the real harbinger of the apocalypse: ignorance of science - A new UCLA study that analyzed disaster films between 1956 and 2016, published in the journal Futures, finds that the public would rather blame global disaster on human greed or ego than on simple ignorance. ] …>The public would rather blame a global disaster on human greed Or, ya know, it makes a much more interesting [[movie]]. It doesn't make much sense to analyze movies and then draw correlations to real life. Movies are made based off of what makes for a unique and interesting plot, not what is realistic. Edit: since everyone seems so…
  - P2: applies / selected Q11424 — “A much more interesting movie” refers generically to a film as a kind of storytelling work, not to a particular title.
- `reddit:comment:dth7dhj:1` **proposed_repair** · baseline entity:Q2553458 (Boy Culture) → entity:Q42048180 (The First Purge)
  - context: [thread title: The First Purge - Official Poster ] …Ohhhh so it was all viral marketing for the [[movie]]? …
  - P2: applies / selected Q42048180 — “The movie” refers to The First Purge, the film identified by the thread title.
- `reddit:comment:dtjm0t7:4` **abstain_no_candidate_selected** · baseline entity:Q2875 (Gone with the Wind (film)) → None (None)
  - context: [thread title: Octavia Spencer plans to buy out Mississippi screening of 'Black Panther' for underserved communities ] …Under served! I kept reading "undeserved" and wondering why a bunch of poor people in Mississippi didn't deserve to see the [[movie]] (or why she would buy them tickets if they didn't deserve it). …
  - P2: applies / candidate_missing  — “The movie” refers to Black Panther, whose Mississippi screening is identified in the thread title.
- `reddit:comment:duyjsox:3` **retained_already_target** · baseline entity:Q11424 (Film) → None (None)
  - context: [thread title: If Netflix offered a premium plan to watch films currently in theater would you sign up? ] …I can’t imagine too much more. You can subscribe to MoviePass for $10 a month and see a [[movie]] a day at the theaters for free(no imax though). …
  - P2: applies / selected Q11424 — “A movie a day” quantifies generically over films available to watch in theaters.
- `reddit:comment:dvvekcq:1` **abstain_context_uncertain** · baseline entity:Q2875 (Gone with the Wind (film)) → None (None)
  - context: [thread title: What's the most WTF scene in an otherwise normal movie? ] …"We have to have a romance in our [[movie]]" "Even with bees?" "Its the formula, Todd" "But why a human, I mean can't we-" "ITS THE FORMULA, NEVER GO AGAINST THE FORMULA" …
  - P2: uncertain / not_run  — In the quoted imagined production discussion, “our movie” refers to Bee Movie, identifiable from the bees, required romance, and human romantic interest.
- `reddit:comment:dwgzweu:0` **abstain_no_candidate_selected** · baseline entity:Q573998 (/Film) → None (None)
  - context: [thread title: Official Discussion: Ready Player One [SPOILERS] ] …After the [[movie]] was done, some girl stood up, cupped her hands, and yelled, “Woooooooo! Where are my 90s gamer kids at?”, and everyone just shuffled out of the theatre. It was cringey as hell. …
  - P2: applies / candidate_missing  — “the movie” refers to the specific film discussed by the thread, Ready Player One.
- `reddit:comment:dwh0nn7:5` **proposed_repair** · baseline nil: (None) → entity:Q834799 (Pokémon: The First Movie)
  - context: [thread title: Official Discussion: Ready Player One [SPOILERS] ] …I saw the first Pokemon mocie in theatres last year for the Pokemon anniversary, and every time someone walked into the theatre before the [[movie]] started there was a guy who would stand up, point at the person who walked in, and shout "A WILD POKEMON TRAINER APPEARS!" and damn it made me want to die. …
  - P2: applies / selected Q834799 — “the movie” refers back to the explicitly mentioned first Pokémon movie.
- `reddit:comment:dyt6uey:0` **retained_already_target** · baseline entity:Q11424 (Film) → None (None)
  - context: [thread title: New poster for "Little Italy" starring Emma Roberts and Hayden Christensen ] …Looks like the [[movie]] poster for a bad early 2000s rom com …
  - P2: applies / selected Q11424 — “movie” is used generically as a modifier identifying the type of poster, not as the name of a particular film.
- `reddit:comment:e0b5u6i:3` **abstain_no_candidate_selected** · baseline entity:Q573998 (/Film) → None (None)
  - context: [thread title: Official Discussion: Hereditary [SPOILERS} ] …me during the first 90 minutes: This is a great slow-burn, Rosemary's Baby-meets-The Exorcist kind of [[movie]]. me during the last thirty minutes: stop the ride I'm going to die. …
  - P2: applies / candidate_missing  — “movie” characterizes the specific film under discussion, Hereditary.
- `reddit:comment:eddn31z:0` **proposed_repair** · baseline entity:Q573998 (/Film) → entity:Q2608065 (The Lego Movie)
  - context: [thread title: What Movie sounded terrible on paper but the execution was great? ] …I thought it would be a great [[movie]] for tots but nobody over 15 would get any enjoyment out of it; saw it anyway because Lego was always one of my favorite toys, loved it …
  - P2: applies / selected Q2608065 — “movie” refers to the particular Lego-based film the commenter expected to appeal only to children, namely The Lego Movie.
- `reddit:comment:edfzon7:1` **proposed_repair** · baseline entity:Q573998 (/Film) → entity:Q11424 (film)
  - context: [thread title: Just started watching Game of Thrones and my god.. every time I see her I can’t stop thinking about how perfect she would be to play Aloy in a Horizon Zero Dawn movie. ] …I agree except the part were there should be a live action [[movie]] …
  - P2: applies / selected Q11424 — “movie” denotes the general category of a contemplated live-action film adaptation; no particular established adaptation project is identified.
- `reddit:comment:edyfecz:3` **proposed_repair** · baseline entity:Q2553458 (Boy Culture) → entity:Q56559254 (Hobbs & Shaw)
  - context: [thread title: New photo from ‘Hobbs and Shaw’, starring Dwayne Johnson, Jason Statham, and Idris Elba ] …No dude it’s just a publicity photo for the film lol not a scene from the [[movie]] …
  - P2: applies / selected Q56559254 — “the movie” refers to Hobbs & Shaw, the film named by the thread title.
- `reddit:comment:eea4c4s:12` **proposed_repair** · baseline entity:Q573998 (/Film) → entity:Q52951815 (John Wick: Chapter 3 – Parabellum)
  - context: [thread title: John Wick: Chapter 3 - Parabellum Official Trailer ] …just ride an actual mustang. Has fantastic horse power. When you're on the run, always look snazzy in a suit, even while trekking through a Goddamned desert. Edit: did they get the guy from iron chef into this [[movie]]? Because he's awesome. …
  - P2: applies / selected Q52951815 — “this movie” refers to John Wick: Chapter 3 – Parabellum, identified by the thread title.
- `reddit:comment:eea5ao0:2` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: John Wick: Chapter 3 - Parabellum Official Trailer ] …Yuuup that's definitely him. Remember him from the old cheesy Double Dragon [[movie]] as well? So bad, but sooooo good. …
  - P2: applies / candidate_missing  — “movie” denotes the particular film Double Dragon, recalled as an old cheesy movie.
- `reddit:comment:eghufyc:0` **abstain_no_candidate_selected** · baseline entity:Q573998 (/Film) → None (None)
  - context: [thread title: ‘Aquaman’s Jason Momoa Joins Killer Cast Of Denis Villenueve’s ‘Dune’ ] …Who ISN'T in this [[movie]] at this rate? …
  - P2: applies / candidate_missing  — “this movie” refers to the Dune film whose cast is discussed in the thread title.
- `reddit:comment:ehkjkmb:0` **proposed_repair** · baseline entity:Q573998 (/Film) → entity:Q1187607 (Edge of Tomorrow)
  - context: [thread title: Warner Bros Has Begun Developing Sequel to Sci-Fi Hit ‘Edge Of Tomorrow’ ] …Yup same [[movie]], but dont give it a stupid name, market it properly and have a bunch of new fans go wow this new movie is so good. …
  - P2: applies / selected Q1187607 — “same movie” anaphorically denotes Edge of Tomorrow, the film identified in the thread title.
- `reddit:comment:ehkjkmb:3` **abstain_no_candidate_selected** · baseline entity:Q573998 (/Film) → None (None)
  - context: [thread title: Warner Bros Has Begun Developing Sequel to Sci-Fi Hit ‘Edge Of Tomorrow’ ] …Yup same movie, but dont give it a stupid name, market it properly and have a bunch of new fans go wow this new [[movie]] is so good. …
  - P2: applies / candidate_missing  — “this new movie” refers to the planned sequel to Edge of Tomorrow discussed in the thread.
- `reddit:comment:ejatfgy:2` **abstain_no_candidate_selected** · baseline entity:Q573998 (/Film) → None (None)
  - context: [thread title: Ridley Scott's 'Alien' has spawned an academic industry that remains unsurpassed. No other film in history, not even 'The Godfather' or 'Psycho', has generated quite the amount of academic research, talks, and papers that 'Alien' has, from biology to post-humanism. ] …Used to play a game with my dad involving this [[movie]]. I was about 8 or so. I'd beg him to watch it. He'd tell me I'd get scared and turn it off again. I'd say no, I'm a big kid now. I don't get scared. He'd put the VHS in and I'd sit next him in his chair, prepared to…
  - P2: applies / candidate_missing  — “this movie” refers to Alien, the film identified by the thread title and subsequently described as frightening.
- `reddit:comment:ejatfgy:7` **abstain_context_uncertain** · baseline entity:Q573998 (/Film) → None (None)
  - context: [thread title: Ridley Scott's 'Alien' has spawned an academic industry that remains unsurpassed. No other film in history, not even 'The Godfather' or 'Psycho', has generated quite the amount of academic research, talks, and papers that 'Alien' has, from biology to post-humanism. ] …and run screaming from the room. Took me several years to watch the entire thing, but sitting right next to my dad with each attempt is one of my favorite memories with him. Edit: Holy crap, I just went and saw a [[movie]] and came back to this. Gold and Silver!? Thank you kind people. …
  - P2: uncertain / not_run  — “a movie” denotes some particular film the commenter had just seen, but the available context does not identify it.
- `reddit:comment:ejau4zq:2` **abstain_no_candidate_selected** · baseline entity:Q2553458 (Boy Culture) → None (None)
  - context: [thread title: Ridley Scott's 'Alien' has spawned an academic industry that remains unsurpassed. No other film in history, not even 'The Godfather' or 'Psycho', has generated quite the amount of academic research, talks, and papers that 'Alien' has, from biology to post-humanism. ] …A fantastic memory you have, and to be honest, I've seen the [[movie]] so many times by now, it's beyond count; nonetheless, every time I do watch it, fully knowing every frame of the movie, I still get scared when the xenomorph starts its hunt. …
  - P2: applies / candidate_missing  — “the movie” refers to Alien, identified in the thread title and reinforced by the mention of the xenomorph.
- `reddit:comment:ejau4zq:3` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: Ridley Scott's 'Alien' has spawned an academic industry that remains unsurpassed. No other film in history, not even 'The Godfather' or 'Psycho', has generated quite the amount of academic research, talks, and papers that 'Alien' has, from biology to post-humanism. ] …A fantastic memory you have, and to be honest, I've seen the movie so many times by now, it's beyond count; nonetheless, every time I do watch it, fully knowing every frame of the [[movie]], I still get scared when the xenomorph starts its hunt. …
  - P2: applies / candidate_missing  — “the movie” refers to Alien; the speaker says they know every frame of it and still find the xenomorph's hunt frightening.
- `reddit:comment:ekgpbui:6` **proposed_repair** · baseline nil: (None) → entity:Q644554 (The Blair Witch Project)
  - context: [thread title: 'The Blair Witch Project' changed horror forever: It created a genre and took advantage of trust in the early internet. Its ingenious premise required it to break all the rules: no script, no jump scares, no music, no professional crew, no special effects. Hysteria became its greatest weapon. ] …I was in high school when this came out and completely bought all the hype - I remember watching a behind the scenes type show about the “found footage” and I was all about it! It was only after I saw the [[movie]] that I realized it was fake - but I remember being creeped the fuck out at the end of it. …
  - P2: applies / selected Q644554 — “movie” refers to the specific film The Blair Witch Project, identified by the thread title and the comment’s discussion of its purported found footage.
- `reddit:post:7nmf6a:1` **does_not_apply_in_context** · baseline entity:Q573998 (/Film) → None (None)
  - context: [thread title: Good movie, bad physics. ] …Good [[movie]], bad physics. …
  - P2: does_not_apply / not_run  — “movie” appears to evaluate a particular film, but the supplied title does not identify which film it is.
- `reddit:post:7sazyu:3` **abstain_no_candidate_selected** · baseline entity:Q573998 (/Film) → None (None)
  - context: [thread title: Michael Bay producing 'Duke Nukem' movie, John Cena in negotiations to star ] …Michael Bay producing 'Duke Nukem' [[movie]], John Cena in negotiations to star …
  - P2: applies / candidate_missing  — “movie” denotes the specific Duke Nukem film adaptation project described as being produced by Michael Bay, with John Cena in negotiations to star.
- `reddit:post:855ijv:2` **proposed_repair** · baseline entity:Q573998 (/Film) → entity:Q11424 (film)
  - context: [thread title: What's the most WTF scene in an otherwise normal movie? ] …What's the most WTF scene in an otherwise normal [[movie]]? …
  - P2: applies / selected Q11424 — “movie” is used generically as a category while asking which otherwise-normal film contains an unusual scene.
- `reddit:post:ad47q3:0` **proposed_repair** · baseline entity:Q2875 (Gone with the Wind (film)) → entity:Q11424 (film)
  - context: [thread title: What Movie sounded terrible on paper but the execution was great? ] …What [[Movie]] sounded terrible on paper but the execution was great? …
  - P2: applies / selected Q11424 — “Movie” is used generically in an open question asking respondents to supply examples, rather than naming one particular work.
- `reddit:post:addjkl:3` **proposed_repair** · baseline entity:Q573998 (/Film) → entity:Q11424 (film)
  - context: [thread title: Just started watching Game of Thrones and my god.. every time I see her I can’t stop thinking about how perfect she would be to play Aloy in a Horizon Zero Dawn movie. ] …Just started watching Game of Thrones and my god.. every time I see her I can’t stop thinking about how perfect she would be to play Aloy in a Horizon Zero Dawn [[movie]]. …
  - P2: applies / selected Q11424 — “movie” describes a hypothetical Horizon Zero Dawn film adaptation in which an unnamed actress could play Aloy; the wording does not establish an actual adaptation project.
- `reddit:post:an5hxz:3` **proposed_repair** · baseline entity:Q573998 (/Film) → entity:Q48671183 (Extremely Wicked, Shockingly Evil and Vile)
  - context: [thread title: Netflix to Acquire Zac Efron Ted Bundy Movie ‘Extremely Wicked, Shockingly Evil and Vile’ ] …Netflix to Acquire Zac Efron Ted Bundy [[Movie]] ‘Extremely Wicked, Shockingly Evil and Vile’ …
  - P2: applies / selected Q48671183 — “Movie” refers to the specifically named Zac Efron Ted Bundy film Extremely Wicked, Shockingly Evil and Vile.

## reddit-el-they

Convention: The pronoun “they” links to the specific entity (a person, group, organization, thing or work) it refers to in the comment or its thread. When it refers to nothing specific (a dummy or generic use) or the referent cannot be established from the text, it stays unlinked.

- `reddit:comment:dt4h0id:1` **proposed_repair** · baseline entity:Q901 (Scientist) → entity:Q277633 (Millennials)
  - context: [thread title: Wealthy millennials are saving their money instead of investing it ] …What's interesting is what [[they]](I guess we, I'm a college student) do put their money into. Millennials apparently invest in the relatively volatile big tech companies, apple, facebook, amazon, tesla, netflix, snapchat, and twitter. …
  - P2: applies / selected Q277633 — “they” refers to millennials, with the writer parenthetically including themself in that group.
- `reddit:comment:dxlzzpc:0` **proposed_repair** · baseline entity:Q901 (Scientist) → entity:Q859257 (fly)
  - context: [thread title: ELI5: Why do flies constantly risk their lives by landing on and flying around me, even when I’ve had a few swipes at them? ] …Because [[they]] don't have the neurological capacity to understand what is going on. In other words, their brain only gas enough power to decide it wants to land on you (for your sweet sweat or whatever) and to make the calculations…
  - P2: applies / selected Q859257 — “they” refers to flies, whose neurological capacity and behavior the comment explains.
- `reddit:comment:dy1x6l9:3` **proposed_repair** · baseline nil: (None) → entity:Q29468 (Republican Party)
  - context: [thread title: Puerto Rico opens bid for statehood, enlists 5.6 million islanders in US ] …The GOP will fight it to the death. [[They]] don't want two more Democratic senators. Especially two brown ones. …
  - P2: applies / selected Q29468 — “They” refers back to the GOP.
- `reddit:comment:dz1e4p5:14` **proposed_repair** · baseline entity:Q901 (Scientist) → entity:Q20660854 (opossum)
  - context: [thread title: Teens charged with brutally killing opossum and her babies on Snapchat ] … Excessive culling of opossums reliably results in a tick population explosion, causing an increase in tick-borne diseases among people, pets, and livestock. They're just not the prettiest animals out there, so [[they]] don't get much sympathy from some people. …
  - P2: applies / selected Q20660854 — “they” refers to opossums, described immediately beforehand as animals that receive little sympathy.
- `reddit:comment:dz1f6mn:0` **proposed_repair** · baseline entity:Q901 (Scientist) → entity:Q20660854 (opossum)
  - context: [thread title: Teens charged with brutally killing opossum and her babies on Snapchat ] …[[They]] are also pretty resistant to rabies. …
  - P2: applies / selected Q20660854 — “They” refers to opossums, the animals established by the post title and thread topic.
- `reddit:comment:eaex23a:4` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: #22 Texas A&M defeats #7 LSU 74-72 in 7th overtime, winning the highest-scoring game in college football history ] …LSU dumped the cooler of gatorade on their coach thinking [[they]] had won before the first OT. He was wet and sticky for an hour and then lost. Bring back tangerine altoids …
  - P2: applies / candidate_missing  — “they” refers to LSU, specifically its football team, which mistakenly believed it had won.
- `reddit:comment:efis9ab:0` **does_not_apply_in_context** · baseline nil: (None) → None (None)
  - context: [thread title: Fast & Furious Presents: Hobbs & Shaw - Official Trailer ] …[[They]] sure are doing a good job making us forget that Jason Statham was a terrorist who orchestrated multiple bombings and murdered Han …
  - P2: does_not_apply / not_run  — “They” suggests unspecified people or organizations responsible for shaping the film franchise's presentation, but the supplied text does not identify them precisely.
- `reddit:comment:eixecw0:11` **abstain_no_candidate_selected** · baseline entity:Q901 (Scientist) → None (None)
  - context: [thread title: America’s system of tipping at restaurants defies all economic logic ] …Tiny restaurants with no table service. Only employees are the owners. They all use Square’s “enter tip amount” buttons before you can get your bill. Why don’t [[they]] just pay themselves more? …
  - P2: applies / candidate_missing  — “they” refers to the owners who are also the only employees of the tiny restaurants.
- `reddit:comment:eixecw0:4` **abstain_no_candidate_selected** · baseline entity:Q901 (Scientist) → None (None)
  - context: [thread title: America’s system of tipping at restaurants defies all economic logic ] …Tiny restaurants with no table service. Only employees are the owners. [[They]] all use Square’s “enter tip amount” buttons before you can get your bill. Why don’t they just pay themselves more? …
  - P2: applies / candidate_missing  — “They” refers back to the owner-operated tiny restaurants described immediately beforehand.
- `reddit:comment:ejejxs2:0` **proposed_repair** · baseline entity:Q901 (Scientist) → entity:Q148 (People's Republic of China)
  - context: [thread title: China destroys 30,000 ‘incorrect’ world maps for not mentioning Arunachal Pradesh and Taiwan as part of its territory ] …Just like [[they]] destroy anything that mentions the Tienanmen square protests of 1989. …
  - P2: applies / selected Q148 — “they” refers to China, or more precisely the Chinese authorities acting for China, as the actor that destroys prohibited materials.
- `reddit:comment:er16i3y:6` **abstain_context_uncertain** · baseline nil: (None) → None (None)
  - context: [thread title: #ImpeachTrumpNow Trends on Twitter: Americans Say President Committed 'Treason' by Saying He Would Take Foreign Information on 2020 Rivals ] …Considering McConnell is blocking all election security bills, this seems like a pretty naked setup to repeat and normalize what happened in 2016. [[They]] need to be shut down, or we may very well watch ourselves slip past the point where our system can peacefully right itself. …
  - P2: uncertain / not_run  — “They” appears to denote actors whom the writer believes should be shut down, but the supplied text does not identify those actors precisely.
- `reddit:post:8hgtbt:4` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: SWAT told Olathe, KS police not to go in, body cams show. They did anyway and killed a woman ] …SWAT told Olathe, KS police not to go in, body cams show. [[They]] did anyway and killed a woman …
  - P2: applies / candidate_missing  — “They” refers to the Olathe, Kansas police whom SWAT had told not to enter.

## reddit-el-women

Convention: “women” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept woman (Wikidata Q467). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

- `reddit:comment:dsgssds:0` **abstain_no_candidate_selected** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: Rose McGowan is selling her house to pay legal fees in fight against Weinstein ] …"Why don't these [[women]] come out sooner?" *reads about Weinstein blacklisting actresses & hiring PI's to harass/intimidate witnesses* "Oh, right." …
  - P2: applies / candidate_missing  — “these women” denotes the actresses and witnesses who came forward about Weinstein and faced alleged blacklisting, harassment, or intimidation.
- `reddit:comment:dt3lz30:4` **retained_already_target** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: ELI5: Why when we are horny we are willing to do something we wouldn't normally want to? ] …Studies show that sexual arousal reduces feelings of disgust. It works for [[women]] and men. Possible reasons for it could be that it allows people to have sex when they otherwise wouldn't, which is a good trait to have for passing on genes. …
  - P2: applies / selected Q467 — Women in general, contrasted with men in a general claim about sexual arousal and disgust.
- `reddit:comment:dt7t3uf:1` **abstain_no_candidate_selected** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: The smarter the man, the better for your relationship, says new research. Intelligence in male individuals predicts both likelihood to get married and likelihood to stay married. The results suggest intelligence to be an evolutionary fitness indicator in mating. ] …It is important to note that, likely for control purposes, they did not test the [[women]] the men were married to. This may very well be demonstrating that smarter *people* have a better time in relationships. …
  - P2: applies / candidate_missing  — The mention denotes the particular role-defined group of women married to the men studied.
- `reddit:comment:el1x9pn:2` **proposed_repair** · baseline entity:Q181784 (Human trafficking) → entity:Q467 (woman)
  - context: [thread title: Uber lets female drivers block male passengers in Saudi Arabia ] …Well I'm sure that's a fear driven preferrence that I would assume makes [[women]] more comfortable driving for uber. …
  - P2: applies / selected Q467 — A general reference to women in the situational context of driving for Uber, rather than a uniquely established organization or bounded group.
- `reddit:comment:el21h0c:3` **retained_already_target** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: Uber lets female drivers block male passengers in Saudi Arabia ] …It's not necessarily a fear driven preference. Simple fact is that most [[women]] in Saudi Arabia are religiously conservative and likely wouldn't want to drive a male passenger even if there were no safety concerns. …
  - P2: applies / selected Q467 — Women in general within the geographic and cultural qualifier Saudi Arabia.
- `reddit:post:7po40m:2` **abstain_no_candidate_selected** · baseline entity:Q181784 (Human trafficking) → None (None)
  - context: [thread title: James Franco Accused of Sexually Exploitative Behavior by 5 Women ] …James Franco Accused of Sexually Exploitative Behavior by 5 [[Women]] …
  - P2: applies / candidate_missing  — The five particular women who accused James Franco of sexually exploitative behavior.
- `reddit:post:7r0vsk:4` **abstain_no_candidate_selected** · baseline nil: (None) → None (None)
  - context: [thread title: North and South Korea agree to carry single flag at Winter Olympics and field joint women's ice hockey team ] …North and South Korea agree to carry single flag at Winter Olympics and field joint [[women]]'s ice hockey team …
  - P2: applies / candidate_missing  — “women” is possessive within the name or description of the joint North and South Korean women's ice hockey team.
- `reddit:post:80cpez:0` **retained_already_target** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: Women reported higher levels of incivility from other women than their male counterparts. In other words, women are ruder to each other than they are to men, or than men are to women, finds researchers in a new study in the Journal of Applied Psychology. ] …[[Women]] reported higher levels of incivility from other women than their male counterparts. In other words, women are ruder to each other than they are to men, or than men are to women, finds researchers in a new study in the…
  - P2: applies / selected Q467 — Women as a general category in a research finding comparing reported workplace incivility involving women and men.
- `reddit:post:80cpez:2` **retained_already_target** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: Women reported higher levels of incivility from other women than their male counterparts. In other words, women are ruder to each other than they are to men, or than men are to women, finds researchers in a new study in the Journal of Applied Psychology. ] …Women reported higher levels of incivility from other [[women]] than their male counterparts. In other words, women are ruder to each other than they are to men, or than men are to women, finds researchers in a new study in the Journal of Applied Psychology. …
  - P2: applies / selected Q467 — A generic reference to women, contrasted with male counterparts in a summary of research findings.
- `reddit:post:80cpez:5` **retained_already_target** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: Women reported higher levels of incivility from other women than their male counterparts. In other words, women are ruder to each other than they are to men, or than men are to women, finds researchers in a new study in the Journal of Applied Psychology. ] …Women reported higher levels of incivility from other women than their male counterparts. In other words, [[women]] are ruder to each other than they are to men, or than men are to women, finds researchers in a new study in the Journal of Applied Psychology. …
  - P2: applies / selected Q467 — A generic reference to women in a generalized comparison of interpersonal rudeness involving men and women.
- `reddit:post:80cpez:8` **retained_already_target** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: Women reported higher levels of incivility from other women than their male counterparts. In other words, women are ruder to each other than they are to men, or than men are to women, finds researchers in a new study in the Journal of Applied Psychology. ] …Women reported higher levels of incivility from other women than their male counterparts. In other words, women are ruder to each other than they are to men, or than men are to [[women]], finds researchers in a new study in the Journal of Applied Psychology. …
  - P2: applies / selected Q467 — A generic reference to women as the recipients of men's behavior in a generalized comparison.
- `reddit:post:8kr6rm:5` **retained_already_target** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: France to fine men up to €750 for wolf-whistling or making sexual comments to women ] …France to fine men up to €750 for wolf-whistling or making sexual comments to [[women]] …
  - P2: applies / selected Q467 — A generic reference to women who may receive wolf-whistling or sexual comments, not a particular established group.
- `reddit:post:8ltbsj:0` **abstain_no_candidate_selected** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: Women accuse Morgan Freeman of inappropriate behavior, harassment ] …[[Women]] accuse Morgan Freeman of inappropriate behavior, harassment …
  - P2: applies / candidate_missing  — A bounded, role-defined group: the women accusing Morgan Freeman of inappropriate behavior and harassment.
- `reddit:post:8n83pd:2` **retained_already_target** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: In a world first, Scotland to roll out free sanitary products for low-income women ] …In a world first, Scotland to roll out free sanitary products for low-income [[women]] …
  - P2: applies / selected Q467 — A generic reference to women narrowed by income status as the intended recipients of free sanitary products.
- `reddit:post:8uqbj1:1` **retained_already_target** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: ELI5: Men and Women have the same body temperature, right? Then why does it seem that on average women are always cold and shower at temperatures exceeding the melting point of galvanized steel? ] …ELI5: Men and [[Women]] have the same body temperature, right? Then why does it seem that on average women are always cold and shower at temperatures exceeding the melting point of galvanized steel? …
  - P2: applies / selected Q467 — A generic reference to women as a sex or gender category in a comparison with men.
- `reddit:post:abixrh:0` **abstain_no_candidate_selected** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: Women say Morocco's invasive 'virginity tests' are assault: Invasively checking vaginal tightness and whether hymens are intact is common in rural Morocco. But women are increasingly publicly opposing this practice. They say the examination constitutes rape ] …[[Women]] say Morocco's invasive 'virginity tests' are assault: Invasively checking vaginal tightness and whether hymens are intact is common in rural Morocco. But women are increasingly publicly opposing this practice. They say…
  - P2: applies / candidate_missing  — A contextual group of women publicly opposing Morocco's invasive virginity-testing practice and characterizing it as assault.
- `reddit:post:abixrh:7` **retained_already_target** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: Women say Morocco's invasive 'virginity tests' are assault: Invasively checking vaginal tightness and whether hymens are intact is common in rural Morocco. But women are increasingly publicly opposing this practice. They say the examination constitutes rape ] …Women say Morocco's invasive 'virginity tests' are assault: Invasively checking vaginal tightness and whether hymens are intact is common in rural Morocco. But [[women]] are increasingly publicly opposing this practice. They say the examination constitutes rape …
  - P2: applies / selected Q467 — The mention refers generally to women, geographically and situationally narrowed to women in Morocco who oppose invasive virginity tests; it does not name a distinct organization or formally established group.
- `reddit:post:bxlbat:3` **retained_already_target** · baseline entity:Q467 (Woman) → None (None)
  - context: [thread title: Margaret Atwood says it's "a form of slavery to force women to have children they can't afford" ] …Margaret Atwood says it's "a form of slavery to force [[women]] to have children they can't afford" …
  - P2: applies / selected Q467 — The mention refers generically to women who may be forced to have children they cannot afford, rather than to a named or otherwise bounded group.

## reddit-el-years

Convention: “years” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept year (Wikidata Q577). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

- `reddit:comment:dt0oat3:2` **proposed_repair** · baseline entity:Q191891 (Fiscal year) → entity:Q577 (year)
  - context: [thread title: ELI5: What makes certain types of cardboard (like pizza boxes) un-recyclable? ] …damn didn’t know this now i feel like a butthole for all the pizza boxes i’ve “recycled” over the [[years]] ? …
  - P2: applies / selected Q577 — An indefinite elapsed time span measured in years.
- `reddit:comment:duq0v6a:6` **proposed_repair** · baseline nil: (None) → entity:Q577 (year)
  - context: [thread title: Official Discussion: Annihilation [SPOILERS] ] …The bear skeleton with a human voice is the creepiest fucking thing I've seen and *heard* in [[years]]. Holy shit. …
  - P2: applies / selected Q577 — An indefinite span extending backward from the present, during which the speaker has not encountered anything comparably creepy.
- `reddit:comment:dw5jcp6:9` **retained_already_target** · baseline entity:Q577 (Year) → None (None)
  - context: [thread title: New data show that extreme weather events have become more frequent over the past 36 years, with a significant uptick in floods and other hydrological events compared even with five years ago ] …top of what should be wetlands. This is a big problem here in Florida. I can imagine its similar in tidal and river flood planes around the world. Too many people want to move to these areas. Plus, more people than 36 [[years]] ago. Equals big problem and increased risk. Edit well a note really: I used the term wetlands to liberally. I was thinking of swampy low lying lands which held rain run off. Which don't exist anymore. Not meaning…
  - P2: applies / selected Q577 — A quantified elapsed-time expression indicating more than 36 years ago.
- `reddit:comment:dwsdyly:2` **retained_already_target** · baseline entity:Q577 (Year) → None (None)
  - context: [thread title: China retaliates for U.S. tariffs, slaps duties on soybeans, planes, autos ] …I so want to build a steel plant in the US now that will be ready in 3 [[years]], out of complete confidence that Trump will make US competitive /s. One of the worst aspects of this is that it is soybean planting decision time (or maybe worse it was last week) in southern US, but its later in…
  - P2: applies / selected Q577 — A quantified duration of three years until a proposed steel plant would be ready.
- `reddit:comment:dxv31yh:9` **retained_already_target** · baseline entity:Q577 (Year) → None (None)
  - context: [thread title: Newly discovered Amazon reef is six times bigger than previously thought, and it extends into oil drilling concessions. Researchers are now calling on the oil company to cancel its drilling project ] …surveys of the GARS were performed exclusively with indirect sampling (i.e., fishing and dredging) (Collette and Ruetzler, 1977; Cordeiro et al., 2015; Moura et al., 2016) Seems that it has been theorized for over 40 [[years]] but nobody actually got a direct look at it until recently. It also seems to not be immediately off shore but rather along the edge of the continental shelf in unusually deep water. …
  - P2: applies / selected Q577 — A quantified duration exceeding 40 years during which the reef had been theorized.
- `reddit:comment:e1e5eln:3` **proposed_repair** · baseline nil: (None) → entity:Q577 (year)
  - context: [thread title: Anthony Kennedy retiring from Supreme Court ] …Damn this court is gonna be conservative for at least 30-40 [[years]]. …
  - P2: applies / selected Q577 — An estimated duration of at least 30 to 40 years for which the court is expected to remain conservative.
- `reddit:comment:eem5xmh:1` **proposed_repair** · baseline nil: (None) → entity:Q577 (year)
  - context: [thread title: China confirms birth of gene-edited babies, blames scientist He Jiankui for breaking rules ] …It feels like that for a few [[years]] now. …
  - P2: applies / selected Q577 — An indefinite recent duration of a few years.
- `reddit:post:817elz:7` **proposed_repair** · baseline nil: (None) → entity:Q577 (year)
  - context: [thread title: Jacksonville State's Norbertas Giga, who came to the US from Lithuania to pursue a basketball career, sees his mom for the first time in 5 years ] …Jacksonville State's Norbertas Giga, who came to the US from Lithuania to pursue a basketball career, sees his mom for the first time in 5 [[years]] …
  - P2: applies / selected Q577 — A quantified five-year interval since Norbertas Giga last saw his mother.
- `reddit:post:86igcf:12` **proposed_repair** · baseline nil: (None) → entity:Q577 (year)
  - context: [thread title: New data show that extreme weather events have become more frequent over the past 36 years, with a significant uptick in floods and other hydrological events compared even with five years ago ] …New data show that extreme weather events have become more frequent over the past 36 years, with a significant uptick in floods and other hydrological events compared even with five [[years]] ago …
  - P2: applies / selected Q577 — “years” is the temporal unit in the quantified elapsed-time expression “five years ago.”
- `reddit:post:86igcf:7` **retained_already_target** · baseline entity:Q577 (Year) → None (None)
  - context: [thread title: New data show that extreme weather events have become more frequent over the past 36 years, with a significant uptick in floods and other hydrological events compared even with five years ago ] …New data show that extreme weather events have become more frequent over the past 36 [[years]], with a significant uptick in floods and other hydrological events compared even with five years ago …
  - P2: applies / selected Q577 — “years” is the temporal unit in the quantified duration “over the past 36 years.”

