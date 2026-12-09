/* Team 103 PIC18F57Q43 pitch carrier. Local presentation and J4 status.
 * xc8-cc -mcpu=18F57Q43 -mdfp=<pack>/xc8 -O1 -o SOLO100.elf SOLO100.c
 * 12 V nominal carrier. Select only modes suitable for the connected load.
 * Change jumpers only with USB and barrel power removed.
 */
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>
#define _XTAL_FREQ 64000000UL
#pragma config FEXTOSC = OFF, RSTOSC = HFINTOSC_64MHZ, LVP = ON
#pragma config WDTE = ON, WDTCPS = WDTCPS_9, WDTCWS = WDTCWS_7, WDTCCS = LFINTOSC


typedef enum { IDLE, JOG, TEST_ARM, TEST_FAULT, TEST_RELEASE, DEMO_TRIP, LOCKED } State;
static State state;
static uint8_t mode, sw1_ticks, release_ticks;
static bool ready, suppress_sw0, fault_observed;
static uint16_t elapsed, sw0_ticks, phase, adc_now, adc_peak;
static const uint16_t duty_counts[] = {400, 1000, 400, 1000};
enum { DEBOUNCE_MS = 30 };
static void clear_latch(void)
{
    LATDbits.LATD3 = 1;
    __delay_us(20);
    LATDbits.LATD3 = 0;
}

static void init_hardware(void)
{
    ANSELBbits.ANSELB4 = 0;
    WPUBbits.WPUB4 = 1; /* Nano SW0, active low */
    TRISBbits.TRISB4 = 1;
    ANSELDbits.ANSELD0 = 0; /* D6 */
    ANSELDbits.ANSELD1 = 0; /* SW1 */
    ANSELDbits.ANSELD2 = 0; /* FAULT_N */
    TRISDbits.TRISD1 = 1;
    TRISDbits.TRISD2 = 1;
    ANSELDbits.ANSELD3 = 0; /* Q1: latch clear */
    ANSELFbits.ANSELF3 = 0; /* Nano LED0, active low */
    ANSELAbits.ANSELA1 = 0; /* U6 arm clock */
    ANSELCbits.ANSELC2 = 0;
    ANSELCbits.ANSELC3 = 0;
    LATAbits.LATA1 = 0;
    LATDbits.LATD0 = 0;
    LATDbits.LATD3 = 0;
    LATFbits.LATF3 = 1;
    LATCbits.LATC2 = 0;
    LATCbits.LATC3 = 0; /* safe startup */
    TRISAbits.TRISA1 = 0;
    TRISDbits.TRISD0 = 0;
    TRISDbits.TRISD3 = 0;
    TRISFbits.TRISF3 = 0;
    clear_latch();
    CCPR1 = 0;
    CCPR2 = 0;
    CCPTMRS0bits.C1TSEL = 1;
    CCPTMRS0bits.C2TSEL = 1;
    CCP2CON = 0x8C;
    CCP1CON = 0x8C; /* right-aligned PWM */
    PPSLOCK = 0x55; PPSLOCK = 0xAA; PPSLOCKbits.PPSLOCKED = 0;
    RC3PPS = 0x16; /* CCP2 */
    ANSELCbits.ANSELC6 = 0;
    ANSELCbits.ANSELC7 = 0;
    LATCbits.LATC6 = 1;
    WPUCbits.WPUC7 = 1;
    TRISCbits.TRISC6 = 0;
    TRISCbits.TRISC7 = 1;
    RC6PPS = 0x20; /* UART1 TX to J4 pin 2 */
    U1RXPPS = 0x17; /* RC7, J4 pin 1 */
    RC2PPS = 0x15; /* CCP1 */
    PPSLOCK = 0x55; PPSLOCK = 0xAA; PPSLOCKbits.PPSLOCKED = 1;
    TRISCbits.TRISC2 = 0;
    TRISCbits.TRISC3 = 0;
    U1BRG = 138;
    U1CON0 = 0xB0;
    U1CON1bits.ON = 1;
    ANSELAbits.ANSELA0 = 1;
    TRISAbits.TRISA0 = 1;
    ADPCH = 0; ADREF = 0; ADCLK = 31; ADACQ = 16;
    ADCON0 = 0x84;
    ADCON0bits.GO = 1;
    T2CLKCON = 1; /* Fosc/4 feeds Timer2. */
    T2PR = 249;
    T2TMR = 0;
    PIR3bits.TMR2IF = 0;
    T2CON = 0xAF; /* prescale 4: 16 kHz PWM; postscale 16: 1 ms flag */
}

static void arm(void)
{
    LATAbits.LATA1 = 1;
    __delay_us(4);
    LATAbits.LATA1 = 0;
}

static void stop(State next)
{
    CCPR1 = 0;
    CCPR2 = 0;
    clear_latch();
    state = next;
    ready = false;
    sw1_ticks = release_ticks = 0;
    elapsed = 0;
}

static void start_jog(void)
{
    ready = false;
    suppress_sw0 = true;
    adc_peak = 0;
    arm();
    if (!PORTDbits.RD2 || PORTDbits.RD1) {
        stop(!PORTDbits.RD2 ? LOCKED : IDLE);
        return;
    }
    if (mode < 2) CCPR1 = duty_counts[mode];
    else CCPR2 = duty_counts[mode];
    state = JOG;
}

/* All time values in this state machine are 1 ms Timer2 postscaled ticks. */
static void tick(bool sw0, bool sw1, bool fault)
{
    if (++phase >= 2000) phase = 0;
    if (state == DEMO_TRIP || state == LOCKED) return;
    if (state == TEST_ARM || state == TEST_FAULT || state == TEST_RELEASE) {
        ++elapsed;
        if (sw1 || (state == TEST_ARM && fault)) {
            stop(fault ? LOCKED : IDLE);
        } else if (state == TEST_ARM && elapsed >= 750) {
            LATDbits.LATD3 = 1;
            state = TEST_FAULT;
            fault_observed = false;
            elapsed = 0;
        } else if (state == TEST_FAULT) {
            if (fault) fault_observed = true;
            if (elapsed >= 750) {
                LATDbits.LATD3 = 0;
                state = TEST_RELEASE;
                elapsed = 0;
            }
        } else if (state == TEST_RELEASE && elapsed >= 50) {
            /* Retain the observed trip for the solo presentation until reset. */
            stop(fault_observed && !fault ? DEMO_TRIP : LOCKED);
        }
        return;
    }
    if (state == JOG) {
        if (fault || !sw1) stop(fault ? LOCKED : IDLE);
        return;
    }
    if (fault) {
        ready = false;
        sw0_ticks = sw1_ticks = release_ticks = 0;
        suppress_sw0 = true;
        return;
    }
    if (!sw0 && !sw1) {
        if (!suppress_sw0 && sw0_ticks >= DEBOUNCE_MS) {
            mode = (mode + 1u) % 4u;
            phase = 0;
        }
        suppress_sw0 = false;
        sw1_ticks = 0;
        sw0_ticks = 0;
        if (release_ticks < 50) ++release_ticks;
        if (release_ticks == 50) ready = true;
        return;
    }
    release_ticks = 0;
    if (!ready) return;
    if (sw0 && sw1) {
        ready = false;
        suppress_sw0 = true;
        sw1_ticks = sw0_ticks = 0;
    } else if (sw0) {
        sw1_ticks = 0;
        if (++sw0_ticks == 1200) {
            ready = false;
            suppress_sw0 = true;
            sw0_ticks = 0;
            /* Exercise the real latch with both driver inputs held low. */
            arm();
            elapsed = 0;
            state = TEST_ARM;
        }
    } else if (sw0_ticks) {
        ready = false;
        suppress_sw0 = true;
        sw0_ticks = 0;
    } else if (++sw1_ticks == DEBOUNCE_MS) {
        start_jog();
    }
}

/* Nonblocking TX keeps serial traffic outside the motor timing path. */
static char report[96];
static uint8_t used, sent;
static void append(const char *p) { while (*p && used < sizeof(report)) report[used++] = *p++; }
static void number(uint16_t n)
{
    char digits[5];
    uint8_t i = 0;
    do { digits[i++] = '0' + n % 10; n /= 10; } while (n);
    while (i && used < sizeof(report)) report[used++] = digits[--i];
}
static void serial_poll(void)
{
    if (!U1FIFObits.RXBE) {
        bool bad = U1ERRIRbits.FERIF || U1ERRIRbits.RXFOIF;
        uint8_t key = U1RXB;
        if (bad) U1ERRIRbits.RXFOIF = 0;
        if (!bad && key == 'X' && state == JOG) stop(IDLE);
        if (!bad && key == '?' && used == sent) {
            static const char *const names[] = {"IDLE","JOG","TEST_ARM","TEST_FAULT","TEST_RELEASE","DEMO_TRIP","LOCKED"};
            used = sent = 0;
            append("PITCH "); append(names[state]);
            append(mode < 2 ? " FWD " : " REV ");
            number(duty_counts[mode] / 10); append("% FAULT=");
            append(PORTDbits.RD2 ? "CLEAR" : "ACTIVE");
            append(" ADC="); number(adc_now); append(" JOG_PEAK="); number(adc_peak);
            append("\r\n");
        }
    }
    if (sent < used && !U1FIFObits.TXBF) U1TXB = report[sent++];
}

void main(void)
{
    init_hardware();
    for (uint8_t i = 0; i < 7; ++i) {
        CLRWDT();
        LATDbits.LATD0 = 1; LATFbits.LATF3 = 0; __delay_ms(100);
        LATDbits.LATD0 = 0; LATFbits.LATF3 = 1; __delay_ms(100);
    }
    for (;;) {
        bool sw0 = !PORTBbits.RB4, sw1 = !PORTDbits.RD1, fault = !PORTDbits.RD2;
        if (state == JOG && (fault || !sw1)) stop(fault ? LOCKED : IDLE);
        if (!ADCON0bits.GO) {
            adc_now = ADRES;
            if (state == JOG && adc_now > adc_peak) adc_peak = adc_now;
            ADCON0bits.GO = 1;
        }
        if (PIR3bits.TMR2IF) {
            PIR3bits.TMR2IF = 0;
            CLRWDT();
            tick(sw0, sw1, fault);
        }
        bool mode_flash = phase < (mode + 1u) * 250u && phase % 250u < 100u;
        LATFbits.LATF3 = !(state == JOG || state == DEMO_TRIP || (state == IDLE && mode_flash));
        if (state == DEMO_TRIP || state == LOCKED) LATDbits.LATD0 = phase % 200u < 100u;
        else if (state == JOG || state == TEST_ARM) LATDbits.LATD0 = 1;
        else LATDbits.LATD0 = (!fault && state == IDLE && phase % 1000u < 150u);
        serial_poll();
    }
}
