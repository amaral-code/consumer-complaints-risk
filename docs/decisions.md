# Decisions and limits

**Only complaints evaluated by the customer have a result.** The site's own "solution index" counts those without evaluation as resolved. This study leaves them out of the rates and shows how many they are.

**What is known at opening.** The model does not receive the answer time, whether the company answered, or the score. The history of each company covers six months and ends two months before.

**Train on six months, stop on one, test on another.** One month stays unused between them, because in real life its results would not be known.

**Simple rules first.** The history of the company alone reaches 92% in the riskiest 10%. Adding the problem reaches 94%. The model only improves the choice inside a company.

**History pulled towards the segment.** A company with few evaluations starts from the average of its segment, with the weight of 50 evaluations. Without this, a company with two complaints would lead every ranking.

**Companies compared with equal problems.** A bank that receives more debt renegotiation has a harder job. The rate of each company is corrected by what its segment gets with the same problems. "Better" and "worse" are only used when the 95% interval does not touch the segment average.

**July 2024 has two date formats.** Half of the file has Excel day numbers. Reading only the common format would lose 58,581 complaints. Each month is rejected if any date falls outside it.

**Answer times above 15 days are errors.** The limit is 10 days plus 5. One month has a value of 1,478,155 days.

**Two zip files the standard library cannot read.** June 2026 uses Deflate64, common in Windows for large files, and May 2026 has a 7z file inside the zip.

**No embeddings.** The plan was to use text. The open data has no text, only categories, and turning categories into sentences would add nothing.
