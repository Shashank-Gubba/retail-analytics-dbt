{% test column_range(model, column_name, minimum, maximum=none) %}
select *
from {{ model }}
where {{ column_name }} < {{ minimum }}
{% if maximum is not none %}
   or {{ column_name }} > {{ maximum }}
{% endif %}
{% endtest %}
