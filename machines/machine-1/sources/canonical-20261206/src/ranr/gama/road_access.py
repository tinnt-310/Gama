"""Versioned conservative motorcar profile, not a certificate of legal road rights.

The metadata snapshot is authoritative evidence of OSM tags only. Untagged access
on ordinary motor roads is an explicit simulation assumption. Context-restricted
roads are excluded rather than silently granted to every vehicle. This sacrifices
some legal destination trips; it cannot create a permission that was not mapped.
"""
MOTOR_HIGHWAYS = frozenset(('motorway motorway_link trunk trunk_link primary primary_link secondary secondary_link tertiary tertiary_link unclassified residential living_street service').split())
ALLOW = frozenset(('yes', 'designated', 'permissive'))
ACCESS_KEYS = ('motorcar', 'motor_vehicle', 'vehicle', 'access')
DIRECTION_KEYS = ('oneway:motorcar', 'oneway:motor_vehicle', 'oneway:vehicle', 'oneway')


def motorcar_profile(tags):
    key = next((k for k in ACCESS_KEYS if k in tags), None)
    value = tags.get(key, 'unspecified')
    reason = None
    if tags.get('highway') not in MOTOR_HIGHWAYS:
        # Generic access=yes never grants motorcars access to pedestrian paths.
        if not (key in ('motorcar', 'motor_vehicle') and value in ALLOW
                and tags.get('highway') in ('track', 'path', 'pedestrian')):
            reason = 'non_motor_highway_or_unknown_class'
    if value not in ALLOW and value != 'unspecified':
        reason = 'explicit_denial' if value == 'no' else 'context_not_granted'
    # No simulated calendar, gross mass or vehicle width is registered yet.
    # Exclusion is explicit and conservative; never ignore a mapped restriction.
    if any(k.endswith(':conditional') and k.split(':')[0] in ACCESS_KEYS + DIRECTION_KEYS
           for k in tags):
        reason = 'conditional_access_conservative_exclusion'
    if any(k in tags for k in ('maxwidth', 'maxwidth:physical', 'maxheight', 'maxheight:physical', 'maxweight', 'maxaxleload')):
        reason = 'unregistered_clearance_conservative_exclusion'
    if tags.get('status') in ('closed', 'abandoned') or tags.get('highway') in ('construction','proposed'):
        reason = 'not_operational'
    dkey = next((k for k in DIRECTION_KEYS if k in tags), None)
    direction = tags.get(dkey, 'yes' if tags.get('junction') in ('roundabout','circular') or tags.get('highway') == 'motorway' else 'no')
    if direction in ('yes','true','1'): direction = 1
    elif direction == '-1': direction = -1
    elif direction in ('no','false','0'): direction = 0
    else:
        direction = 0
        reason = 'unsupported_direction_conservative_exclusion'
    return dict(admitted=reason is None, reason=reason or 'ordinary_motorcar_road',
                access_key=key, access=value, direction=direction,
                permission_evidence='ASSUMED' if value=='unspecified' else 'VERIFIED_OSM_TAG_NOT_FIELD_RIGHT')
