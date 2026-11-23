# Copyright (c) 2026, WSO2 LLC. (https://www.wso2.com).
#
# WSO2 LLC. licenses this file to you under the Apache License,
# Version 2.0 (the "License"); you may not use this file except
# in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied. See the License for the
# specific language governing permissions and limitations
# under the License.
"""Statistics for the report: Wilson intervals, a Cochran-Mantel-Haenszel test across tasks, bootstrap medians."""
import math, random, statistics


def wilson(passed, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = passed / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def cmh(strata):
    """strata: (a_pass, a_fail, b_pass, b_fail) per task. Returns (common odds ratio, chi2, p) or None.

    Two-sided, with continuity correction; strata with fewer than two runs or no variance don't count.
    """
    num = den = diff = var = 0.0
    used = 0
    for a, b, c, d in strata:
        n = a + b + c + d
        if n < 2:
            continue
        v = (a + b) * (c + d) * (a + c) * (b + d) / (n * n * (n - 1))
        if v == 0:
            continue
        used += 1
        diff += a - (a + b) * (a + c) / n
        var += v
        num += a * d / n
        den += b * c / n
    if not used or var == 0:
        return None
    chi2 = max(0.0, abs(diff) - 0.5) ** 2 / var
    p = math.erfc(math.sqrt(chi2 / 2))
    odds = num / den if den else math.inf
    return odds, chi2, p


def bootstrap_median_diff(xs, ys, iters=4000, seed=7):
    """95% interval for median(xs) - median(ys), resampling each arm."""
    if len(xs) < 2 or len(ys) < 2:
        return None
    rng = random.Random(seed)
    diffs = sorted(statistics.median(rng.choices(xs, k=len(xs))) - statistics.median(rng.choices(ys, k=len(ys)))
                   for _ in range(iters))
    return (diffs[int(0.025 * iters)], diffs[int(0.975 * iters) - 1])
