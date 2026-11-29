// k6 load test for arbiter POST /generate (same shape as arbiter's k6/load_test.js).
// Each request = 3 sequential LLM calls (analyze -> generate -> review).
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://arbiter:8000';
const DESCRIPTIONS = [
  'A Python Flask web app with PostgreSQL and Redis',
  'A Node.js microservice that processes messages from RabbitMQ',
  'A Java Spring Boot REST API with MySQL and Elasticsearch',
  'A static website served by nginx with TLS termination',
  'A Go gRPC service with MongoDB and Prometheus metrics',
  'A scheduled Python ETL job that runs every hour',
];

export const options = {
  scenarios: {
    ramp: {
      executor: 'ramping-vus',
      startVUs: 1,
      stages: [
        { duration: '1m', target: 4 },
        { duration: '2m', target: 8 },
        { duration: '30s', target: 0 },
      ],
    },
  },
  thresholds: { http_req_failed: ['rate<0.05'] },
};

export default function () {
  const body = JSON.stringify({
    description: DESCRIPTIONS[Math.floor(Math.random() * DESCRIPTIONS.length)],
    namespace: 'demo',
    replicas: 2,
  });
  const res = http.post(`${BASE_URL}/generate`, body, {
    headers: { 'Content-Type': 'application/json' },
    timeout: '300s',
    tags: { config: __ENV.CONFIG || 'unknown' },
  });
  check(res, { 'status 200': (r) => r.status === 200 });
  sleep(1);
}
