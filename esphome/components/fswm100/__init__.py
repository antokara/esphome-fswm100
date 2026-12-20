from copy import deepcopy
import math

from esphome import automation, pins
import esphome.codegen as cg
from esphome.components import ads1115, binary_sensor, number, sensor, switch
from esphome.components.ads1xxx import MUX_GAIN_SCHEMA, mux_gain_bits
from esphome.components.ads1115.sensor import DATA_RATES, RESOLUTION, SAMPLERATE
import esphome.config_validation as cv
from esphome.const import (
    CONF_ALPHA,
    CONF_BASELINE,
    CONF_FILTERS,
    CONF_FLOW,
    CONF_ID,
    CONF_MAX_VALUE,
    CONF_MIN_VALUE,
    CONF_MODE,
    CONF_NAME,
    CONF_OPTIMISTIC,
    CONF_PERIOD,
    CONF_PRESSURE,
    CONF_RESOLUTION,
    CONF_SAMPLE_RATE,
    CONF_SEND_EVERY,
    CONF_SEND_FIRST_AT,
    CONF_TYPE_ID,
    DEVICE_CLASS_DURATION,
    DEVICE_CLASS_EMPTY,
    DEVICE_CLASS_MOVING,
    DEVICE_CLASS_PRESSURE,
    DEVICE_CLASS_PROBLEM,
    DEVICE_CLASS_VOLUME_FLOW_RATE,
    ENTITY_CATEGORY_CONFIG,
    ENTITY_CATEGORY_DIAGNOSTIC,
    ICON_FAN,
    ICON_GAUGE,
    ICON_PULSE,
    ICON_TIMELAPSE,
    ICON_WATER,
    UNIT_EMPTY,
    UNIT_SECOND,
)

#
# Make sure to autload the required components.
# Otherwise, the code will not compile and
# it will complain. For example:
#  fatal error: esphome/components/switch/switch.h: No such file or directory
#
AUTO_LOAD = ["sensor", "binary_sensor", "number", "switch"]

# makes them required in the config
# since those are shared components...
DEPENDENCIES = ["i2c", "ads1115"]

# @see https://github.com/elupus/home-assistant/blob/ffc5f436eedbbc4920fe16b809681d83cfddb3af/homeassistant/const.py#L1045
GALLONS_PER_MINUTE = "gal/min"
UNIT_PSI = "psi"

# configuration keys
CONF_FLOW_IR = "flow_ir"
CONF_PULSE = "pulse"
CONF_GPIO_PIN_KEY = "gpio_pin"
CONF_MIN_VOLTAGE = "min_voltage"
CONF_MAX_VOLTAGE = "max_voltage"
CONF_MIN_PRESSURE = "min_pressure"
CONF_MAX_PRESSURE = "max_pressure"
CONF_FLOW_CORRELATION_DROP_PERC = "flow_correlation_drop_perc"
CONF_FLOW_CORRELATION_WINDOW_MULTIPLIER = "flow_correlation_window_multiplier"
CONF_FLOW_CORRELATION_FAULT_COUNTER_THRESHOLD = (
    "flow_correlation_fault_counter_threshold"
)
CONF_FLOW_RATE_TIME_BETWEEN_PULSES_MULTIPLIER = (
    "flow_rate_time_between_pulses_multiplier"
)
CONF_FAULT_TIME_SINCE_FLOW_IR_ACTIVITY_MULTIPLIER = (
    "fault_time_since_flow_ir_activity_multiplier"
)
CONF_FAULT_FLOW_TIMEOUT_MULTIPLIER = "fault_flow_timeout_multiplier"
CONF_INACTIVITY_FAULT_COUNTER_THRESHOLD = "inactivity_fault_counter_threshold"
CONF_DEBUG_PUBLISH_INTERVAL_MS = "debug_publish_interval_ms"
CONF_CALIBRATION = "calibration"
CONF_TEST = "test"
CONF_EFFECTIVE_NOISE_FLOOR = "effective_noise_floor"
CONF_NOISE_INVERSE_CURVE_K = "noise_inverse_curve_k"
CONF_NOISE_INVERSE_CURVE_C = "noise_inverse_curve_c"
CONF_MIN_DURATION = "min_duration"
CONF_MIN_VOLUME = "min_volume"
CONF_MAX_VOLUME = "max_volume"
CONF_RATE_VOLUME = "rate_volume"
CONF_RATE_TIME = "rate_time"
CONF_PRESSURE_TEST = "pressure_test"
CONF_STATUS_LED = "status_led"
CONF_RED = "red"
CONF_GREEN = "green"
CONF_BLUE = "blue"

# diagnostic keys
DIAG_FLOW_PROBLEM = "flow_problem"
DIAG_FLOW_IR_PROBLEM = "flow_ir_problem"
DIAG_PULSE_PROBLEM = "pulse_problem"
DIAG_PRESSURE_PROBLEM = "pressure_problem"

# icons
ICON_TIMER_PLAY_OUTLINE = "mdi:timer-play-outline"
ICON_ALERT_CIRCLE = "mdi:alert-circle"

# the nameppace for our component
fswm100_ns = cg.esphome_ns.namespace("fswm100")

# the C++ class names
FSWM100Component = fswm100_ns.class_("FSWM100", cg.Component)
PulseSensor = fswm100_ns.class_("PulseSensor", binary_sensor.BinarySensor)
PressureSensor = fswm100_ns.class_("PressureSensor", sensor.Sensor)
PressureTestSensor = fswm100_ns.class_("PressureTestSensor", sensor.Sensor)
FlowIrSensor = fswm100_ns.class_("FlowIrSensor", binary_sensor.BinarySensor)
FlowSensor = fswm100_ns.class_("FlowSensor", sensor.Sensor)
PressureSensorCalibration = fswm100_ns.class_(
    "PressureSensorCalibration", number.Number, cg.Component
)
PressureSensorTest = fswm100_ns.class_(
    "PressureSensorTest", switch.Switch, cg.Component
)
FlowSensorMinDuration = fswm100_ns.class_(
    "FlowSensorMinDuration", number.Number, cg.Component
)
FlowSensorProblemSensor = fswm100_ns.class_(
    "FlowSensorProblemSensor", binary_sensor.BinarySensor
)
FlowIrSensorProblemSensor = fswm100_ns.class_(
    "FlowIrSensorProblemSensor", binary_sensor.BinarySensor
)
PulseSensorProblemSensor = fswm100_ns.class_(
    "PulseSensorProblemSensor", binary_sensor.BinarySensor
)
PressureSensorProblemSensor = fswm100_ns.class_(
    "PressureSensorProblemSensor", binary_sensor.BinarySensor
)


def _ads1115_config_bits(config):
    rate = config[CONF_SAMPLE_RATE].enum_value
    return mux_gain_bits(config) | rate << 5


def _ads1115_conversion_delay_ms(config):
    resolution = config[CONF_RESOLUTION].enum_value
    rate = config[CONF_SAMPLE_RATE].enum_value
    sps = DATA_RATES[resolution][rate]
    return math.ceil(1000 / sps + 0.5)


CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(FSWM100Component),
        # Require the ID of an existing ads1115 component
        cv.GenerateID(ads1115.CONF_ADS1115_ID): cv.use_id(ads1115.ADS1115Component),
        # Flow Sensor
        cv.Required(CONF_FLOW): sensor.sensor_schema(
            FlowSensor,
            icon=ICON_WATER,
            unit_of_measurement=GALLONS_PER_MINUTE,
            device_class=DEVICE_CLASS_VOLUME_FLOW_RATE,
        ).extend(
            {
                cv.GenerateID(): cv.declare_id(FlowSensor),
                cv.Optional(CONF_MIN_VOLUME, default=0.07): cv.float_,
                cv.Optional(CONF_MAX_VOLUME, default=15.0): cv.float_,
                cv.Optional(CONF_RATE_TIME, default=60.0): cv.float_,
                cv.Optional(
                    CONF_FLOW_RATE_TIME_BETWEEN_PULSES_MULTIPLIER, default=1.25
                ): cv.float_,
                cv.Optional(
                    CONF_FAULT_TIME_SINCE_FLOW_IR_ACTIVITY_MULTIPLIER, default=3.0
                ): cv.float_,
                cv.Optional(
                    CONF_INACTIVITY_FAULT_COUNTER_THRESHOLD, default=3
                ): cv.int_,
                cv.Optional(
                    CONF_MIN_DURATION,
                    default={
                        CONF_NAME: "Min. Flow Duration",
                    },
                ): number.number_schema(
                    FlowSensorMinDuration,
                    icon=ICON_TIMER_PLAY_OUTLINE,
                    unit_of_measurement=UNIT_SECOND,
                    device_class=DEVICE_CLASS_DURATION,
                    entity_category=ENTITY_CATEGORY_CONFIG,
                ).extend(
                    {
                        cv.Optional(CONF_MODE, default="BOX"): cv.enum(
                            number.NUMBER_MODES
                        ),
                    }
                ),
            }
        ),
        # Flow IR Sensor
        cv.Required(CONF_FLOW_IR): binary_sensor.binary_sensor_schema(
            FlowIrSensor, icon=ICON_FAN, device_class=DEVICE_CLASS_MOVING
        ).extend(
            {
                cv.GenerateID(): cv.declare_id(FlowIrSensor),
                cv.Optional(CONF_NOISE_INVERSE_CURVE_K, default=0.1): cv.float_,
                cv.Optional(CONF_NOISE_INVERSE_CURVE_C, default=1.0): cv.float_,
                cv.Optional(CONF_MIN_VOLTAGE, default=2.0): cv.float_,
                cv.Optional(CONF_MAX_VOLTAGE, default=3.0): cv.float_,
                cv.Optional(CONF_DEBUG_PUBLISH_INTERVAL_MS, default=30000): cv.int_,
                # ads1115 properties
                **MUX_GAIN_SCHEMA,
                cv.Optional(CONF_RESOLUTION, default="16_BITS"): cv.enum(
                    RESOLUTION, upper=True, space="_"
                ),
                cv.Optional(CONF_SAMPLE_RATE, default="860"): cv.enum(
                    SAMPLERATE, string=True
                ),
            }
        ),
        # Pulse Sensor
        cv.Required(CONF_PULSE): binary_sensor.binary_sensor_schema(
            PulseSensor, icon=ICON_PULSE, device_class=DEVICE_CLASS_EMPTY
        ).extend(
            {
                cv.GenerateID(): cv.declare_id(PulseSensor),
                cv.Required(CONF_GPIO_PIN_KEY): pins.gpio_input_pin_schema,
                cv.Optional(CONF_RATE_VOLUME, default=1): cv.float_,
                cv.Optional(CONF_FAULT_FLOW_TIMEOUT_MULTIPLIER, default=1.5): cv.float_,
                cv.Optional(
                    CONF_INACTIVITY_FAULT_COUNTER_THRESHOLD, default=3
                ): cv.int_,
            }
        ),
        # Pressure Sensor
        cv.Required(CONF_PRESSURE): sensor.sensor_schema(
            PressureSensor,
            icon=ICON_GAUGE,
            unit_of_measurement=UNIT_PSI,
            device_class=DEVICE_CLASS_PRESSURE,
        ).extend(
            {
                cv.GenerateID(): cv.declare_id(PressureSensor),
                cv.Optional(CONF_EFFECTIVE_NOISE_FLOOR, default=0.05): cv.float_,
                cv.Optional(CONF_MIN_VOLTAGE, default=0.5): cv.float_,
                cv.Optional(CONF_MAX_VOLTAGE, default=4.5): cv.float_,
                cv.Optional(CONF_MIN_PRESSURE, default=0): cv.float_,
                cv.Optional(CONF_MAX_PRESSURE, default=100): cv.float_,
                cv.Optional(CONF_FLOW_CORRELATION_DROP_PERC, default=5.0): cv.float_,
                cv.Optional(
                    CONF_FLOW_CORRELATION_WINDOW_MULTIPLIER, default=3.0
                ): cv.float_,
                cv.Optional(
                    CONF_FLOW_CORRELATION_FAULT_COUNTER_THRESHOLD, default=5
                ): cv.int_,
                cv.Optional(
                    CONF_CALIBRATION,
                    default={
                        CONF_NAME: "Pressure Calibration",
                    },
                ): number.number_schema(
                    PressureSensorCalibration,
                    icon=ICON_GAUGE,
                    unit_of_measurement=UNIT_EMPTY,
                    device_class=DEVICE_CLASS_EMPTY,
                    entity_category=ENTITY_CATEGORY_CONFIG,
                ).extend(
                    {
                        cv.Optional(CONF_MODE, default="BOX"): cv.enum(
                            number.NUMBER_MODES
                        ),
                    }
                ),
                cv.Optional(
                    CONF_TEST,
                    default={
                        CONF_NAME: "Pressure Test",
                    },
                ): switch.switch_schema(
                    PressureSensorTest,
                    icon=ICON_TIMELAPSE,
                    entity_category=ENTITY_CATEGORY_CONFIG,
                ),
                # ADS1115 properties
                **MUX_GAIN_SCHEMA,
                cv.Optional(CONF_SAMPLE_RATE, default="860"): cv.enum(
                    SAMPLERATE, string=True
                ),
                cv.Optional(CONF_RESOLUTION, default="16_BITS"): cv.enum(
                    RESOLUTION, upper=True, space="_"
                ),
            }
        ),
        # Pressure Test Sensor
        cv.Required(CONF_PRESSURE_TEST): sensor.sensor_schema(
            PressureTestSensor,
            icon=ICON_GAUGE,
            unit_of_measurement=UNIT_PSI,
            device_class=DEVICE_CLASS_PRESSURE,
        ).extend(
            {
                cv.GenerateID(): cv.declare_id(PressureTestSensor),
            }
        ),
        # Status LED
        cv.Required(CONF_STATUS_LED): cv.Schema(
            {
                cv.Required(CONF_RED): pins.gpio_output_pin_schema,
                cv.Required(CONF_GREEN): pins.gpio_output_pin_schema,
                cv.Required(CONF_BLUE): pins.gpio_output_pin_schema,
            }
        ),
        # Diagnostic
        cv.Optional(
            DIAG_FLOW_PROBLEM,
            default={
                CONF_NAME: "Flow Sensor Problem",
            },
        ): binary_sensor.binary_sensor_schema(
            FlowSensorProblemSensor,
            icon=ICON_ALERT_CIRCLE,
            device_class=DEVICE_CLASS_PROBLEM,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        cv.Optional(
            DIAG_FLOW_IR_PROBLEM,
            default={
                CONF_NAME: "Flow IR Sensor Problem",
            },
        ): binary_sensor.binary_sensor_schema(
            FlowIrSensorProblemSensor,
            icon=ICON_ALERT_CIRCLE,
            device_class=DEVICE_CLASS_PROBLEM,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        cv.Optional(
            DIAG_PULSE_PROBLEM,
            default={
                CONF_NAME: "Pulse Sensor Problem",
            },
        ): binary_sensor.binary_sensor_schema(
            PulseSensorProblemSensor,
            icon=ICON_ALERT_CIRCLE,
            device_class=DEVICE_CLASS_PROBLEM,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        cv.Optional(
            DIAG_PRESSURE_PROBLEM,
            default={
                CONF_NAME: "Pressure Sensor Problem",
            },
        ): binary_sensor.binary_sensor_schema(
            PressureSensorProblemSensor,
            icon=ICON_ALERT_CIRCLE,
            device_class=DEVICE_CLASS_PROBLEM,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config):
    # our Main (external component) "fswm100" configuration...
    # instantiate the FSWM100 class
    fswm100 = cg.new_Pvariable(config[CONF_ID])
    # register it as a component with ESPHome
    await cg.register_component(fswm100, config)

    # Get a C++ variable representing the shared ADS1115 component
    shared_ads1115 = await cg.get_variable(config[ads1115.CONF_ADS1115_ID])
    # Call the C++ method to set the ADS1115 parent
    cg.add(fswm100.set_ads1115(shared_ads1115))

    # status led configuration
    if status_led_config := config.get(CONF_STATUS_LED):
        cg.add(
            fswm100.set_status_led(
                await cg.gpio_pin_expression(status_led_config[CONF_RED]),
                await cg.gpio_pin_expression(status_led_config[CONF_GREEN]),
                await cg.gpio_pin_expression(status_led_config[CONF_BLUE]),
            )
        )

    # pulse configuration
    if pulse_config := config.get(CONF_PULSE):
        # create an instance of our custom BinarySensor "PulseSensor" class
        # passing the FSWM100 class instance to its constructor
        pulseSensor = cg.new_Pvariable(pulse_config[CONF_ID], fswm100)
        # register the sensor class instance
        await binary_sensor.register_binary_sensor(pulseSensor, pulse_config)
        # set the PulseSensor class instance reference
        # to the FSWM100 class instance
        cg.add(fswm100.set_pulse_sensor(pulseSensor))
        # create a configuration object instance from the "pulse.gpio_pin" config
        pulse_sensor_pin = await cg.gpio_pin_expression(pulse_config[CONF_GPIO_PIN_KEY])
        # setup the "pulseSensor" class instance, passing it the config
        cg.add(
            pulseSensor.setup(
                pulse_sensor_pin,
                pulse_config[CONF_RATE_VOLUME],
                pulse_config[CONF_FAULT_FLOW_TIMEOUT_MULTIPLIER],
                pulse_config[CONF_INACTIVITY_FAULT_COUNTER_THRESHOLD],
            )
        )

    # Flow IR
    if flow_ir_config := config.get(CONF_FLOW_IR):
        # create an instance of our custom Sensor "FlowIrSensor" class
        # passing the FSWM100 class instance to its constructor
        flowIrSensor = cg.new_Pvariable(flow_ir_config[CONF_ID], fswm100)
        # register the sensor class instance
        await binary_sensor.register_binary_sensor(flowIrSensor, flow_ir_config)
        # set the FlowIrSensor class instance reference
        # to the FSWM100 class instance
        cg.add(fswm100.set_flow_ir_sensor(flowIrSensor))
        # setup the "flowIrSensor" class instance, passing it the config
        cg.add(
            flowIrSensor.setup(
                flow_ir_config[CONF_NOISE_INVERSE_CURVE_K],
                flow_ir_config[CONF_NOISE_INVERSE_CURVE_C],
                flow_ir_config[CONF_MIN_VOLTAGE],
                flow_ir_config[CONF_MAX_VOLTAGE],
                flow_ir_config[CONF_DEBUG_PUBLISH_INTERVAL_MS],
                _ads1115_config_bits(flow_ir_config),
                _ads1115_conversion_delay_ms(flow_ir_config),
            )
        )

    # Flow
    if flow_config := config.get(CONF_FLOW):
        # create an instance of our custom Sensor "FlowSensor" class
        # passing the FSWM100 class instance to its constructor
        flowSensor = cg.new_Pvariable(flow_config[CONF_ID], fswm100)
        # register the sensor class instance
        await sensor.register_sensor(flowSensor, flow_config)
        # set the FlowSensor class instance reference
        # to the FSWM100 class instance
        cg.add(fswm100.set_flow_sensor(flowSensor))
        # Generate the C++ lambda that will act as our filter factory
        filters = await build_filters(flow_config.get(CONF_FILTERS, []), flowSensor)
        setup_args = (
            flow_config[CONF_MIN_VOLUME],
            flow_config[CONF_MAX_VOLUME],
            flow_config[CONF_RATE_TIME],
            flow_config[CONF_FLOW_RATE_TIME_BETWEEN_PULSES_MULTIPLIER],
            flow_config[CONF_FAULT_TIME_SINCE_FLOW_IR_ACTIVITY_MULTIPLIER],
            flow_config[CONF_INACTIVITY_FAULT_COUNTER_THRESHOLD],
        )
        if filters:
            cg.add_define("USE_SENSOR_FILTER")
            cg.add(flowSensor.setup(filters[0], *setup_args))
        else:
            cg.add(flowSensor.setup(*setup_args))
        # flow active duration configuration
        if flow_min_duration_config := flow_config.get(CONF_MIN_DURATION):
            flowSensorMinDuration = cg.new_Pvariable(
                flow_min_duration_config[CONF_ID],
                fswm100,
            )
            # register the sensor class instance
            await number.register_number(
                flowSensorMinDuration,
                flow_min_duration_config,
                min_value=1,
                max_value=120,
                step=1,
            )
            cg.add(flowSensorMinDuration.setup())
            # set the FlowSensorMinDuration class instance reference
            # to the FSWM100 class instance
            cg.add(fswm100.set_flow_sensor_min_duration(flowSensorMinDuration))

    # Pressure
    if pressure_config := config.get(CONF_PRESSURE):
        # create an instance of our custom Sensor "PressureSensor" class
        # passing the FSWM100 class instance to its constructor
        pressureSensor = cg.new_Pvariable(pressure_config[CONF_ID], fswm100)
        # register the sensor class instance
        await sensor.register_sensor(pressureSensor, pressure_config)
        # set the PressureSensor class instance reference
        # to the FSWM100 class instance
        cg.add(fswm100.set_pressure_sensor(pressureSensor))
        # setup the "pressureSensor" class instance, passing it the config
        cg.add(
            pressureSensor.setup(
                pressure_config[CONF_EFFECTIVE_NOISE_FLOOR],
                pressure_config[CONF_MIN_VOLTAGE],
                pressure_config[CONF_MAX_VOLTAGE],
                pressure_config[CONF_MIN_PRESSURE],
                pressure_config[CONF_MAX_PRESSURE],
                pressure_config[CONF_FLOW_CORRELATION_DROP_PERC],
                pressure_config[CONF_FLOW_CORRELATION_WINDOW_MULTIPLIER],
                pressure_config[CONF_FLOW_CORRELATION_FAULT_COUNTER_THRESHOLD],
                # ADS1115 properties
                _ads1115_config_bits(pressure_config),
                _ads1115_conversion_delay_ms(pressure_config),
            )
        )
        # pressure calibration configuration
        if pressure_calibration_config := pressure_config.get(CONF_CALIBRATION):
            pressureSensorCalibration = cg.new_Pvariable(
                pressure_calibration_config[CONF_ID],
                fswm100,
            )
            # register the sensor class instance
            await number.register_number(
                pressureSensorCalibration,
                pressure_calibration_config,
                min_value=0.1,
                max_value=2.0,
                step=0.01,
            )
            cg.add(pressureSensorCalibration.setup())
            # set the PressureSensorCalibration class instance reference
            # to the FSWM100 class instance
            cg.add(fswm100.set_pressure_sensor_calibration(pressureSensorCalibration))
        # pressure test configuration
        if pressure_test_config := pressure_config.get(CONF_TEST):
            pressureSensorTest = cg.new_Pvariable(
                pressure_test_config[CONF_ID],
                fswm100,
            )
            # register the sensor class instance
            await switch.register_switch(
                pressureSensorTest,
                pressure_test_config,
            )
            cg.add(pressureSensorTest.setup())
            # set the PressureSensorTest class instance reference
            # to the FSWM100 class instance
            cg.add(fswm100.set_pressure_sensor_test(pressureSensorTest))
    # Pressure Test Sensor
    if pressure_test_config := config.get(CONF_PRESSURE_TEST):
        # create an instance of our custom Sensor "pressureTestSensor" class
        # passing the FSWM100 class instance to its constructor
        pressureTestSensor = cg.new_Pvariable(pressure_test_config[CONF_ID], fswm100)
        # register the sensor class instance
        await sensor.register_sensor(pressureTestSensor, pressure_test_config)
        # set the PressureSensor class instance reference
        # to the FSWM100 class instance
        cg.add(fswm100.set_pressure_test_sensor(pressureTestSensor))
        filters = await build_filters(
            pressure_test_config.get(CONF_FILTERS, []), pressureTestSensor
        )
        if filters:
            cg.add_define("USE_SENSOR_FILTER")
            cg.add(pressureTestSensor.setup(filters[0]))
        else:
            cg.add(pressureTestSensor.setup())
    # Diagnostic
    if diag_flow_problem_config := config.get(DIAG_FLOW_PROBLEM):
        # create an instance of our custom BinarySensor "FlowSensorProblemSensor" class
        # passing the FSWM100 class instance to its constructor
        flowProblemSensor = cg.new_Pvariable(diag_flow_problem_config[CONF_ID], fswm100)
        # register the sensor class instance
        await binary_sensor.register_binary_sensor(
            flowProblemSensor, diag_flow_problem_config
        )
        # set the FlowSensorProblemSensor class instance reference
        # to the FSWM100 class instance
        cg.add(fswm100.set_flow_problem_sensor(flowProblemSensor))
        # setup the "FlowSensorProblemSensor" class instance, passing it the config
        cg.add(flowProblemSensor.setup())
    if diag_ir_flow_problem_config := config.get(DIAG_FLOW_IR_PROBLEM):
        # create an instance of our custom BinarySensor "FlowIrSensorProblemSensor" class
        # passing the FSWM100 class instance to its constructor
        flowIrProblemSensor = cg.new_Pvariable(
            diag_ir_flow_problem_config[CONF_ID], fswm100
        )
        # register the sensor class instance
        await binary_sensor.register_binary_sensor(
            flowIrProblemSensor, diag_ir_flow_problem_config
        )
        # set the FlowIrSensorProblemSensor class instance reference
        # to the FSWM100 class instance
        cg.add(fswm100.set_flow_ir_problem_sensor(flowIrProblemSensor))
        # setup the "FlowIrSensorProblemSensor" class instance, passing it the config
        cg.add(flowIrProblemSensor.setup())
    if diag_pulse_problem_config := config.get(DIAG_PULSE_PROBLEM):
        # create an instance of our custom BinarySensor "PulseSensorProblemSensor" class
        # passing the FSWM100 class instance to its constructor
        pulseProblemSensor = cg.new_Pvariable(
            diag_pulse_problem_config[CONF_ID], fswm100
        )
        # register the sensor class instance
        await binary_sensor.register_binary_sensor(
            pulseProblemSensor, diag_pulse_problem_config
        )
        # set the PulseSensorProblemSensor class instance reference
        # to the FSWM100 class instance
        cg.add(fswm100.set_pulse_problem_sensor(pulseProblemSensor))
        # setup the "PulseSensorProblemSensor" class instance, passing it the config
        cg.add(pulseProblemSensor.setup())
    if diag_pressure_problem_config := config.get(DIAG_PRESSURE_PROBLEM):
        # create an instance of our custom BinarySensor "PressureSensorProblemSensor" class
        # passing the FSWM100 class instance to its constructor
        pressureProblemSensor = cg.new_Pvariable(
            diag_pressure_problem_config[CONF_ID], fswm100
        )
        # register the sensor class instance
        await binary_sensor.register_binary_sensor(
            pressureProblemSensor, diag_pressure_problem_config
        )
        # set the PressureSensorProblemSensor class instance reference
        # to the FSWM100 class instance
        cg.add(fswm100.set_pressure_problem_sensor(pressureProblemSensor))
        # setup the "PressureSensorProblemSensor" class instance, passing it the config
        cg.add(pressureProblemSensor.setup())


async def build_filters(config, owner):
    namespaced_config = []
    for index, conf in enumerate(config):
        namespaced_conf = deepcopy(conf)
        type_id = namespaced_conf[CONF_TYPE_ID].copy()
        type_id.id = f"{owner}_{type_id.id}_{index}"
        namespaced_conf[CONF_TYPE_ID] = type_id
        namespaced_config.append(namespaced_conf)
    if not namespaced_config:
        return []

    filter_vars = []
    for conf in namespaced_config:
        filter_key = next(key for key in conf if key != CONF_TYPE_ID)
        filter_config = conf[filter_key]
        type_id = conf[CONF_TYPE_ID]
        if filter_key == "delta":
            if not isinstance(filter_config, dict):
                filter_config = {CONF_MIN_VALUE: filter_config}
            baseline = filter_config.get(CONF_BASELINE)
            if baseline is not None and not isinstance(baseline, (float, int)):
                raise cv.Invalid(
                    "FSWM100 fresh delta filter factories support numeric baselines only"
                )
            ref = cg.MockObj("x") if baseline is None else baseline
            # pylint: disable=protected-access
            bounds = [sensor._delta_bound(filter_config[CONF_MIN_VALUE])]  # noqa: SLF001
            if (max_value := filter_config.get(CONF_MAX_VALUE)) is not None:
                bounds.append(sensor._delta_bound(max_value))  # noqa: SLF001
            # pylint: enable=protected-access
            pcts = [pct for _, pct in bounds]
            while pcts and not pcts[-1]:
                pcts.pop()
            passes = (
                sensor.sensor_ns.delta_passes.template(*pcts)
                if pcts
                else sensor.sensor_ns.delta_passes
            )
            call = passes(
                cg.MockObj(sensor.DELTA_VALUE),
                ref,
                *(value for value, _ in bounds),
            )
            accept = automation.apply_static_function(
                type_id,
                cg.bool_,
                [(cg.float_, "x"), (cg.float_, sensor.DELTA_VALUE)],
                [f"return {call};"],
                share=False,
            )
            filter_vars.append(cg.new_Pvariable(type_id, accept))
        elif filter_key == "exponential_moving_average":
            filter_vars.append(
                cg.new_Pvariable(
                    type_id,
                    filter_config[CONF_ALPHA],
                    filter_config[CONF_SEND_EVERY],
                    filter_config[CONF_SEND_FIRST_AT],
                )
            )
        elif filter_key == "heartbeat":
            if isinstance(filter_config, dict):
                period = filter_config[CONF_PERIOD]
                var = cg.new_Pvariable(type_id, period)
                cg.add(var.set_optimistic(filter_config[CONF_OPTIMISTIC]))
            else:
                period = filter_config
                var = cg.new_Pvariable(type_id, period)
            filter_vars.append(var)
        else:
            raise cv.Invalid(
                f"FSWM100 fresh filter factory does not support filter '{filter_key}'"
            )
    cg.add_global(cg.RawStatement("#include <new>"))

    freshen_statements = []
    pointers = []
    for conf, filter_var in zip(namespaced_config, filter_vars, strict=True):
        filter_key = next(key for key in conf if key != CONF_TYPE_ID)
        filter_config = conf[filter_key]
        pointer = str(filter_var)
        type_id = conf[CONF_TYPE_ID]

        if filter_key == "delta":
            freshen_statements.append(
                f"{pointer}->~DeltaFilter(); "
                f"new ({pointer}) esphome::sensor::DeltaFilter(esphome__{type_id.id}__fn);"
            )
        elif filter_key == "exponential_moving_average":
            alpha = filter_config[CONF_ALPHA]
            send_every = filter_config[CONF_SEND_EVERY]
            send_first_at = filter_config[CONF_SEND_FIRST_AT]
            freshen_statements.append(
                f"{pointer}->~ExponentialMovingAverageFilter(); "
                f"new ({pointer}) esphome::sensor::ExponentialMovingAverageFilter("
                f"{cg.safe_exp(alpha)}, {send_every}, {send_first_at});"
            )
        elif filter_key == "heartbeat":
            optimistic = False
            if isinstance(filter_config, dict):
                period = filter_config[CONF_PERIOD]
                optimistic = filter_config[CONF_OPTIMISTIC]
            else:
                period = filter_config
            freshen_statements.append(
                f"{pointer}->~HeartbeatFilter(); "
                f"new ({pointer}) esphome::sensor::HeartbeatFilter("
                f"{period.total_milliseconds}); "
                f"{pointer}->set_optimistic({'true' if optimistic else 'false'});"
            )
        pointers.append(pointer)

    factory = cg.RawExpression(
        "[]() -> std::vector<esphome::sensor::Filter *> { "
        + " ".join(freshen_statements)
        + f" return {{{', '.join(pointers)}}}; "
        + "}"
    )
    return [factory]
