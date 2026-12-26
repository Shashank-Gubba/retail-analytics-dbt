{% macro cents_to_dollars(expression) %}
    round(({{ expression }})::numeric / 100, 2)
{% endmacro %}
