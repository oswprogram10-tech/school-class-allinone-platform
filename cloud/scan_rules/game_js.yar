// Think-Grow static game package rules (YARA-X). Written in-house; no third-party
// rule text is copied here. severity "high" rejects an upload, "low" is shown to
// the reviewer only. Keep high rules to unmistakable indicators to limit false
// positives on teacher-made games.

rule game_eicar_test_string
{
    meta:
        severity = "high"
        description = "EICAR antivirus test string"
    strings:
        $eicar = "EICAR-STANDARD-ANTIVIRUS-TEST-FILE"
    condition:
        $eicar
}

rule game_browser_miner
{
    meta:
        severity = "high"
        description = "Browser cryptocurrency miner indicator"
    strings:
        $a1 = "coinhive" nocase
        $a2 = "CoinHive.Anonymous" nocase
        $a3 = "coin-hive.com" nocase
        $a4 = "cryptonight" nocase
        $a5 = "stratum+tcp://" nocase
        $a6 = "webminepool" nocase
        $a7 = "crypto-loot" nocase
    condition:
        any of them
}

rule game_packed_eval_packer
{
    meta:
        severity = "low"
        description = "Dean Edwards style packed eval"
    strings:
        $p = "eval(function(p,a,c,k,e,"
    condition:
        $p
}

rule game_eval_decoded_payload
{
    meta:
        severity = "low"
        description = "eval of an atob/unescape decoded string"
    strings:
        $a = "eval(atob("
        $b = "eval(unescape("
    condition:
        any of them
}

rule game_document_write_unescape
{
    meta:
        severity = "low"
        description = "document.write of an unescaped string"
    strings:
        $a = "document.write(unescape("
    condition:
        $a
}

rule game_password_input
{
    meta:
        severity = "low"
        description = "Password input field in a game page"
    strings:
        $in = /<input[^>]{0,200}type\s*=\s*["']password["']/ nocase
    condition:
        $in
}

rule game_send_beacon
{
    meta:
        severity = "low"
        description = "navigator.sendBeacon call"
    strings:
        $a = "navigator.sendBeacon("
    condition:
        $a
}

rule game_cookie_with_network
{
    meta:
        severity = "low"
        description = "document.cookie together with an image or fetch request"
    strings:
        $cookie = "document.cookie"
        $img = "new Image"
        $fetch = "fetch("
    condition:
        $cookie and ($img or $fetch)
}

rule game_many_fromcharcode
{
    meta:
        severity = "low"
        description = "String.fromCharCode used 30 or more times"
    strings:
        $a = "String.fromCharCode("
    condition:
        #a >= 30
}

rule game_external_websocket
{
    meta:
        severity = "low"
        description = "WebSocket connection to an external address"
    strings:
        $any = /WebSocket\(\s*["']wss?:\/\/[^"']{1,100}/
        $local = /WebSocket\(\s*["']wss?:\/\/(localhost|127\.0\.0\.1)/
    condition:
        #any > #local
}

rule game_hidden_iframe
{
    meta:
        severity = "low"
        description = "Hidden or zero-size iframe"
    strings:
        $f = /<iframe[^>]{0,200}(width\s*=\s*["']?0|height\s*=\s*["']?0|display\s*:\s*none|visibility\s*:\s*hidden)/ nocase
    condition:
        $f
}
