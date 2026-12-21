# API Load Test Benchmark

## Environment

- Hardware: Apple MacBook Air M2
- OS: macOS Tahoe 26.3.1 (arm64)
- Deployment: Local Docker Compose
- Load generator: Locust 2.48.0
- Endpoint: `POST /api/score`
- Test configuration: Continuous requests, no artificial wait time
- Statistics: Reset after ramp-up; steady-state measurements

## Results

| Metric | 20 Concurrent Users | 30 Concurrent Users |
|---|---:|---:|
| Duration | 150 sec | 150 sec |
| Total requests | 12,656 | 13,888 |
| Failed requests | 0 | 0 |
| Failure rate | 0% | 0% |
| Throughput | 86.29 req/s | 96.20 req/s |
| Average latency | 231.49 ms | 311.57 ms |
| p50 latency | 210 ms | 300 ms |
| p95 latency | 380 ms | 480 ms |
| p99 latency | 720 ms | 650 ms |
| Maximum latency | 1,243.81 ms | 1,339.61 ms |

## Observations

- Both tests completed with zero failed requests.
- Throughput increased by approximately 11.5% when concurrency increased from 20 to 30 users.
- Average latency increased from approximately 231 ms to 312 ms.
- p95 latency increased from 380 ms to 480 ms.
- The p99 value was lower in the 30-user run; percentile variation should not be interpreted as a consistent latency improvement.

The results suggest diminishing throughput gains as concurrency increases, alongside higher average and p95 latency.

## Limitations

- These are local benchmark results on a single development machine.
- Results depend on hardware, Docker configuration, model, database state, and workload.
- They do not establish production capacity or performance under distributed traffic.
- Only the scoring endpoint was benchmarked.

## Reproducibility

The original Locust outputs are retained in `reports/`:

- `locust_20_users_steady_stats.csv`
- `locust_20_users_steady_stats_history.csv`
- `locust_30_users_steady_stats.csv`
- `locust_30_users_steady_stats_history.csv`

Both runs used 150 seconds of steady-state traffic after ramp-up, with statistics reset after ramp-up.
