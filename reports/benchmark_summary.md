
# Fraud Scoring API — Load Test Benchmark

## Test Environment
- Tool: Locust 2.48.0
- Deployment: Docker Compose
- API: FastAPI
- Database: PostgreSQL 16
- Cache: Redis 7

## Test Configuration
- Concurrent users: 5
- Spawn rate: 1 user/second
- Duration: 60 seconds
- Endpoint: POST /api/score
- Test type: Individual transaction scoring

## Results

| Metric | Result |
|---|---:|
| Total requests | 190 |
| Failed requests | 0 |
| Failure rate | 0% |
| Throughput | 3.206 RPS |
| Average latency | 38.59 ms |
| Median (p50) | 28 ms |
| p95 latency | 54 ms |
| p99 latency | 400 ms |
| Maximum latency | 1406.74 ms |

## Conclusion

The Fraud Scoring API successfully processed all 190
requests under a five-user concurrent load test.

The measured p50 latency was 28 ms and p95 latency
was 54 ms, with zero failed requests.

These measurements represent a local baseline and
should not be interpreted as production capacity.
