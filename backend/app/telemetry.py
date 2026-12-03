"""OpenTelemetry tracer and Prometheus metrics. Spans are also persisted by the runtime for in-app trace views."""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram

SERVICE = "p27-hierarchical-delegation"
tracer = trace.get_tracer(SERVICE, "1.0.0")

runs_finished = Counter("p27_runs", "Terminal run outcomes", ["reason"])
hops = Counter("p27_delegation_hops", "Delegation hop decisions", ["decision", "reason"])
tool_attempts = Counter("p27_tool_attempts", "Tool attempts by outcome", ["tool", "outcome"])
run_seconds = Histogram(
    "p27_run_seconds",
    "End-to-end delegation run latency",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 30, 60),
)


def configure_tracing() -> TracerProvider:
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE}))
    trace.set_tracer_provider(provider)
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces")))
    return provider
