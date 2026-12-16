def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_federation(stats, final_s):
    final_ns = round(final_s * 1e9)
    require(stats["gazebo"]["ns"] == final_ns > 0, "Gazebo clock differs from pose recording")
    for role in ("rmf", "nav2"):
        relay = stats[role]["relay"]
        require(
            relay["ns"] == final_ns and relay["samples"] > 1 and 0 <= stats[role]["max_lag_s"] <= 1.5,
            f"{role} clock failed to follow Gazebo",
        )
