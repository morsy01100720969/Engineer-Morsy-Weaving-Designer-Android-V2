package com.engineermorsy.weavingdesigner

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlin.math.round

private val Navy = Color(0xFF17365D)
private val Ink = Color(0xFF243447)
private val Paper = Color(0xFFF4F6F9)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MaterialTheme { WeavingDesigner() } }
    }
}

private fun makeTieUp(
    key: String,
    shafts: Int,
    treadles: Int
): List<MutableList<Int>> {
    val m = MutableList(shafts) { MutableList(treadles) { 0 } }

    for (t in 0 until treadles) {
        for (s in 0 until shafts) {
            val on = when (key) {
                "plain_1_1" -> s % 2 == t % 2
                "twill_2_2_z" -> ((s - t + shafts) % shafts) < 2
                "twill_2_2_s" -> ((s + t) % shafts) < 2
                "satin_5_warp" -> s == (t * 2) % shafts
                else -> false
            }
            if (on) m[s][t] = 1
        }
    }
    return m
}

private fun makePegPlan(
    tie: List<List<Int>>,
    tread: List<List<Int>>,
    shafts: Int,
    picks: Int,
    treadles: Int
): List<List<Int>> {
    return List(shafts) { s ->
        List(picks) { y ->
            val raised = (0 until treadles).any { t ->
                tread[y][t] == 1 && tie[s][t] == 1
            }
            if (raised) 1 else 0
        }
    }
}

@Composable
fun WeavingDesigner() {
    val shafts = 4
    val treadles = 4
    val picks = 24

    var tieUp by remember {
        mutableStateOf(makeTieUp("plain_1_1", shafts, treadles))
    }

    var treadling by remember {
        mutableStateOf(
            List(picks) { y ->
                MutableList(treadles) { t ->
                    if (t == y % 2) 1 else 0
                }
            }
        )
    }

    var tab by remember { mutableIntStateOf(0) }
    var status by remember {
        mutableStateOf("الرباط السادة جاهز. اضغط على الخلايا لتعديلها.")
    }

    var warpDensity by remember { mutableStateOf("25") }
    var weftDensity by remember { mutableStateOf("26") }
    var warpCount by remember { mutableStateOf("30") }
    var weftCount by remember { mutableStateOf("30") }
    var warpCrimp by remember { mutableStateOf("8") }
    var weftCrimp by remember { mutableStateOf("6") }
    var gsmResult by remember { mutableStateOf("") }

    val peg = remember(tieUp, treadling) {
        makePegPlan(tieUp, treadling, shafts, picks, treadles)
    }

    Column(
        Modifier
            .fillMaxSize()
            .background(Paper)
            .padding(12.dp)
    ) {
        Image(
            painter = painterResource(id = R.drawable.engineer_morsy_logo),
            contentDescription = "Engineer MORSY official logo",
            modifier = Modifier
                .fillMaxWidth()
                .height(104.dp),
            contentScale = ContentScale.Fit
        )

        Text(
            "Weaving Designer • Android 0.3",
            color = Ink,
            style = MaterialTheme.typography.bodySmall
        )

        Spacer(Modifier.height(10.dp))

        Row(
            Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            listOf("الرباط", "الدوس", "Peg Plan", "حساب GSM")
                .forEachIndexed { i, label ->
                    FilterChip(
                        selected = tab == i,
                        onClick = { tab = i },
                        label = { Text(label) }
                    )
                }
        }

        Spacer(Modifier.height(8.dp))

        when (tab) {
            0 -> {
                Text(
                    "مكتبة التراكيب",
                    fontWeight = FontWeight.Bold,
                    color = Navy
                )

                Row(
                    Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    listOf(
                        "سادة 1/1" to "plain_1_1",
                        "مبرد Z" to "twill_2_2_z",
                        "مبرد S" to "twill_2_2_s",
                        "أطلس" to "satin_5_warp"
                    ).forEach { (label, key) ->
                        OutlinedButton(onClick = {
                            tieUp = makeTieUp(key, shafts, treadles)
                            status = "تم اختيار $label وتحديث مصفوفة الرباط"
                        }) {
                            Text(label)
                        }
                    }
                }

                Spacer(Modifier.height(8.dp))

                Text("مصفوفة الرباط: الإطارات × الدواسات", color = Ink)

                MatrixGrid(
                    matrix = tieUp,
                    rowTitle = "إطار",
                    colTitle = "دواسة",
                    onCell = { r, c ->
                        tieUp = tieUp.mapIndexed { ri, row ->
                            row.mapIndexed { ci, v ->
                                if (ri == r && ci == c) 1 - v else v
                            }.toMutableList()
                        }
                        status = "تم تعديل خلية الرباط"
                    }
                )
            }

            1 -> {
                Text(
                    "مصفوفة الدوس: الحدفة × الدواسات",
                    fontWeight = FontWeight.Bold,
                    color = Navy
                )

                Text(
                    "كل صف يمثل حدفة. اضغط لتحديد الدواسة المستخدمة.",
                    style = MaterialTheme.typography.bodySmall
                )

                MatrixGrid(
                    matrix = treadling,
                    rowTitle = "حدفة",
                    colTitle = "دوس",
                    onCell = { r, c ->
                        treadling = treadling.mapIndexed { ri, row ->
                            row.mapIndexed { ci, v ->
                                if (ri == r) {
                                    if (ci == c) 1 - v else 0
                                } else {
                                    v
                                }
                            }.toMutableList()
                        }
                        status = "تم تعديل الدوس؛ Peg Plan يتحدث تلقائياً"
                    }
                )
            }

            2 -> {
                Text(
                    "مخطط Peg Plan الناتج تلقائياً",
                    fontWeight = FontWeight.Bold,
                    color = Navy
                )

                Text(
                    "ناتج دمج الرباط مع الدوس. عدّل الرباط أو الدوس لتحديثه.",
                    style = MaterialTheme.typography.bodySmall
                )

                MatrixGrid(
                    matrix = peg,
                    rowTitle = "إطار",
                    colTitle = "حدفة",
                    onCell = { _, _ ->
                        status = "Peg Plan محسوب تلقائياً ولا يعدّل مباشرة"
                    },
                    readOnly = true
                )
            }

            else -> {
                Text(
                    "حساب وزن المتر المربع GSM",
                    fontWeight = FontWeight.Bold,
                    color = Navy
                )

                NumberField("كثافة السدى (طرف/سم)", warpDensity) {
                    warpDensity = it
                }

                NumberField("كثافة اللحمة (حدفة/سم)", weftDensity) {
                    weftDensity = it
                }

                NumberField("نمرة السدى Tex", warpCount) {
                    warpCount = it
                }

                NumberField("نمرة اللحمة Tex", weftCount) {
                    weftCount = it
                }

                NumberField("تعريج السدى %", warpCrimp) {
                    warpCrimp = it
                }

                NumberField("تعريج اللحمة %", weftCrimp) {
                    weftCrimp = it
                }

                Button(
                    onClick = {
                        val wd = warpDensity.toDoubleOrNull()
                        val fd = weftDensity.toDoubleOrNull()
                        val wt = warpCount.toDoubleOrNull()
                        val ft = weftCount.toDoubleOrNull()
                        val wc = warpCrimp.toDoubleOrNull()
                        val fc = weftCrimp.toDoubleOrNull()

                        if (
                            listOf(wd, fd, wt, ft, wc, fc).any { it == null } ||
                            wt!! <= 0 || ft!! <= 0
                        ) {
                            gsmResult =
                                "راجع القيم المدخلة؛ النمرة يجب أن تكون أكبر من صفر."
                        } else {
                            val wg =
                                wd!! * 100.0 * wt!! / 1000.0 *
                                (1.0 + wc!! / 100.0)

                            val fg =
                                fd!! * 100.0 * ft!! / 1000.0 *
                                (1.0 + fc!! / 100.0)

                            gsmResult =
                                "وزن السدى: ${fmt(wg)} g/m²\n" +
                                "وزن اللحمة: ${fmt(fg)} g/m²\n" +
                                "الوزن النظري الكلي: ${fmt(wg + fg)} g/m²"
                        }
                    },
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("احسب الوزن النظري")
                }

                if (gsmResult.isNotBlank()) {
                    Text(
                        gsmResult,
                        color = Navy,
                        fontWeight = FontWeight.Bold
                    )
                }

                Text(
                    "ملاحظة: المدخلات هنا بالنظام Tex. " +
                    "ستضاف تحويلات النمر ومناطق الكثافة في مراحل النقل التالية.",
                    style = MaterialTheme.typography.bodySmall
                )
            }
        }

        Spacer(Modifier.height(8.dp))

        Text(
            status,
            color = Navy,
            style = MaterialTheme.typography.bodySmall
        )

        Spacer(Modifier.height(4.dp))

        Text(
            "النسخة 0.3: إضافة شعار Engineer MORSY الرسمي. " +
            "هذه نسخة تطويرية ولم تكتمل بعد بقية أدوات V26.",
            style = MaterialTheme.typography.labelSmall,
            color = Ink
        )
    }
}

private fun fmt(v: Double): String {
    return (round(v * 100.0) / 100.0).toString()
}

@Composable
private fun NumberField(
    label: String,
    value: String,
    onValue: (String) -> Unit
) {
    OutlinedTextField(
        value = value,
        onValueChange = onValue,
        label = { Text(label) },
        singleLine = true,
        modifier = Modifier.fillMaxWidth()
    )
}

@Composable
private fun MatrixGrid(
    matrix: List<List<Int>>,
    rowTitle: String,
    colTitle: String,
    onCell: (Int, Int) -> Unit,
    readOnly: Boolean = false
) {
    Column(
        Modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier.width(54.dp),
                contentAlignment = Alignment.Center
            ) {
                Text(rowTitle, style = MaterialTheme.typography.labelSmall)
            }

            matrix.firstOrNull()?.indices?.forEach { c ->
                Box(
                    Modifier
                        .width(34.dp)
                        .height(28.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text("${c + 1}", style = MaterialTheme.typography.labelSmall)
                }
            }
        }

        matrix.forEachIndexed { r, row ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    Modifier
                        .width(54.dp)
                        .height(32.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text("${r + 1}", style = MaterialTheme.typography.labelSmall)
                }

                row.forEachIndexed { c, value ->
                    Box(
                        Modifier
                            .padding(1.dp)
                            .size(width = 32.dp, height = 29.dp)
                            .background(
                                if (value == 1) Navy else Color.White,
                                RoundedCornerShape(4.dp)
                            )
                            .clickable(enabled = !readOnly) {
                                onCell(r, c)
                            },
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            if (value == 1) "●" else "·",
                            color = if (value == 1) Color.White else Color.LightGray
                        )
                    }
                }
            }
        }
    }
}
