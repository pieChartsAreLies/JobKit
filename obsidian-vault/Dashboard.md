---
type: Dashboard
---

# Job Search Dashboard

## Active Pipeline

```dataview
TABLE score, recommendation, date_discovered
FROM "Companies"
WHERE type = "Job Post"
SORT score DESC
```

## Apply Queue (Score 7+)

```dataview
TABLE company, role, score, salary_range
FROM "Companies"
WHERE score >= 7 AND applied = false
SORT score DESC
```

## Applied

```dataview
TABLE company, role, date_applied, score
FROM "Companies"
WHERE applied = true
SORT date_applied DESC
```

## Score Distribution

```dataview
TABLE WITHOUT ID
  score as "Score",
  length(rows) as "Count"
FROM "Companies"
WHERE type = "Job Post"
GROUP BY score
SORT score DESC
```
