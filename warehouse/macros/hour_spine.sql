{# One row per hour between two timestamps (inclusive), as column `measured_at`. #}
{% macro hour_spine(first, last) %}
  {{ return(adapter.dispatch('hour_spine')(first, last)) }}
{% endmacro %}

{% macro bigquery__hour_spine(first, last) %}
  unnest(generate_timestamp_array({{ first }}, {{ last }}, interval 1 hour)) as measured_at
{% endmacro %}

{% macro duckdb__hour_spine(first, last) %}
  unnest(generate_series({{ first }}, {{ last }}, interval 1 hour)) as spine(measured_at)
{% endmacro %}
