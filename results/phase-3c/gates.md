# Recorded joint gates

Errors are maxima over synchronized endpoints. The energy threshold uses the original trapezoid rule.

|Experiment|Case|LI %|Max shell %|Max boundary RMS %|Failed gates|
|---|---|---:|---:|---:|---|
|sweep|base|-1.0500|0.1182|2.753e-13|LI|
|sweep|sync-fast|-1.4200|0.0301|2.511e-13|LI|
|sweep|sync-slow|0.3811|0.4630|1.68e-13|momentum|
|sweep|local-fine|-1.0177|0.1162|2.527e-13|LI|
|sweep|local-coarse|-1.1786|0.1259|1.68e-13|LI|
|sweep|scale|-1.0817|0.1205|1.598e-13|LI|
|sweep|cut|-0.9979|0.1103|0.05442|momentum|
|sweep|buffer|-0.6696|0.0721|2.022|boundary, momentum|
|sweep|domains4|-1.0509|0.1182|1.838e-13|LI|
|sweep|domains8|-1.0526|0.1184|1.567e-13|LI|
|frequency|2-False|0.4174|0.4608|1.642e-13|PASS|
|frequency|2-True|0.3090|0.4616|1.638e-13|PASS|
|frequency|4-False|-1.0167|0.1161|1.761e-13|LI|
|frequency|4-True|-1.0431|0.1163|2.03e-13|LI|
|frequency|8-False|-1.3875|0.0281|2.177e-13|LI|
|frequency|8-True|-1.3927|0.0282|2.463e-13|LI|
|frequency|16-False|-1.4809|0.0060|2.274e-13|LI|
|frequency|16-True|-1.4809|0.0060|2.111e-13|LI|
|late-frequency|8-False|-11.3983|6.1551|1.642e-13|LI, power, density|
|late-frequency|8-True|-12.2196|4.5867|1.638e-13|LI, power, density|
|late-frequency|16-False|-3.1499|1.5539|1.642e-13|LI|
|late-frequency|16-True|-3.2043|1.1828|1.835e-13|LI|
|late-frequency|32-False|-0.9852|0.3155|2.808e-13|PASS|
|late-frequency|32-True|-0.9925|0.2404|2.657e-13|PASS|
|holdout|early|-1.2653|0.0134|1.602e-13|LI|
|holdout|late|-1.6248|0.3887|1.207e-13|LI|
